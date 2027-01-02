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
    installer_sha1='5d2c8ec94e91cdab61fcd0f3184428d3fd5aec22',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, True, False, None, False, False, False, False"
            ", False, False), ((('by_label', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "'short'), (('blocks', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), "
            "(('preds', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('phi_home"
            "', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('typed_loop_phis'"
            ", True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('entry_states', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('joins', True, True, N"
            "one, True, False, None, False, None), 'instance', 'factory', 'short'), (('loops', True, True, None, True, "
            "False, None, False, None), 'instance', 'factory', 'short'), (('loop_unprofiled_ints', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'factory', 'short'), (('loop_members', True, True, None, True, "
            "False, None, False, None), 'instance', 'factory', 'short'), (('loop_reentered', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'factory', 'short'), (('loop_number_locals', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', 'short'), (('handlers', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'factory', 'short'), (('in_handler', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'value', False), (('no_frameless_attrs', True, True, None, True, False, None, False"
            ", None), 'instance', 'factory', 'short'), (('landings', True, True, None, True, False, None, False, None),"
            " 'instance', 'factory', 'short'), (('landing_pop_except_offsets', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'factory', 'short'), (('in_stopval_landing', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'value', False), (('landing_entries', True, True, None, True, False, None, False,"
            " None), 'instance', 'factory', 'short'), (('dispatch', True, True, None, True, False, None, False, None), "
            "'instance', 'value', 'short'), (('dispatch_at', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'value', 'short'), (('resumed', True, True, None, True, False, None, False, None), 'instance', 'value"
            "', False), (('await_end', True, True, None, True, False, None, False, None), 'instance', 'value', 'short')"
            ", (('await_done', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False),"
            " ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.cfgstate', 'CfgState'),
    ),
)
def _process_dataclass__5d2c8ec94e91cdab61fcd0f3184428d3fd5aec22():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__await_done__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__default__await_end__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__dispatch__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__dispatch_at__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__in_handler__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__in_stopval_landing__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__loop_number_locals__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__resumed__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__factory__blocks__ = __dc_gen__spec__.fields[1].default_factory
        __dc_gen__init__factory__entry_states__ = __dc_gen__spec__.fields[5].default_factory
        __dc_gen__init__factory__handlers__ = __dc_gen__spec__.fields[12].default_factory
        __dc_gen__init__factory__joins__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__landing_entries__ = __dc_gen__spec__.fields[18].default_factory
        __dc_gen__init__factory__landing_pop_except_offsets__ = __dc_gen__spec__.fields[16].default_factory
        __dc_gen__init__factory__landings__ = __dc_gen__spec__.fields[15].default_factory
        __dc_gen__init__factory__loop_members__ = __dc_gen__spec__.fields[9].default_factory
        __dc_gen__init__factory__loop_reentered__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory__loop_unprofiled_ints__ = __dc_gen__spec__.fields[8].default_factory
        __dc_gen__init__factory__loops__ = __dc_gen__spec__.fields[7].default_factory
        __dc_gen__init__factory__no_frameless_attrs__ = __dc_gen__spec__.fields[14].default_factory
        __dc_gen__init__factory__phi_home__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__preds__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__init__factory__typed_loop_phis__ = __dc_gen__spec__.fields[4].default_factory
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
                    self.by_label == other.by_label and
                    self.blocks == other.blocks and
                    self.preds == other.preds and
                    self.phi_home == other.phi_home and
                    self.typed_loop_phis == other.typed_loop_phis and
                    self.entry_states == other.entry_states and
                    self.joins == other.joins and
                    self.loops == other.loops and
                    self.loop_unprofiled_ints == other.loop_unprofiled_ints and
                    self.loop_members == other.loop_members and
                    self.loop_reentered == other.loop_reentered and
                    self.loop_number_locals == other.loop_number_locals and
                    self.handlers == other.handlers and
                    self.in_handler == other.in_handler and
                    self.no_frameless_attrs == other.no_frameless_attrs and
                    self.landings == other.landings and
                    self.landing_pop_except_offsets == other.landing_pop_except_offsets and
                    self.in_stopval_landing == other.in_stopval_landing and
                    self.landing_entries == other.landing_entries and
                    self.dispatch == other.dispatch and
                    self.dispatch_at == other.dispatch_at and
                    self.resumed == other.resumed and
                    self.await_end == other.await_end and
                    self.await_done == other.await_done
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            by_label,
            blocks=__dc_gen__HAS_DEFAULT_FACTORY__,
            preds=__dc_gen__HAS_DEFAULT_FACTORY__,
            phi_home=__dc_gen__HAS_DEFAULT_FACTORY__,
            typed_loop_phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            entry_states=__dc_gen__HAS_DEFAULT_FACTORY__,
            joins=__dc_gen__HAS_DEFAULT_FACTORY__,
            loops=__dc_gen__HAS_DEFAULT_FACTORY__,
            loop_unprofiled_ints=__dc_gen__HAS_DEFAULT_FACTORY__,
            loop_members=__dc_gen__HAS_DEFAULT_FACTORY__,
            loop_reentered=__dc_gen__HAS_DEFAULT_FACTORY__,
            loop_number_locals=__dc_gen__init__default__loop_number_locals__,
            handlers=__dc_gen__HAS_DEFAULT_FACTORY__,
            in_handler=__dc_gen__init__default__in_handler__,
            no_frameless_attrs=__dc_gen__HAS_DEFAULT_FACTORY__,
            landings=__dc_gen__HAS_DEFAULT_FACTORY__,
            landing_pop_except_offsets=__dc_gen__HAS_DEFAULT_FACTORY__,
            in_stopval_landing=__dc_gen__init__default__in_stopval_landing__,
            landing_entries=__dc_gen__HAS_DEFAULT_FACTORY__,
            dispatch=__dc_gen__init__default__dispatch__,
            dispatch_at=__dc_gen__init__default__dispatch_at__,
            resumed=__dc_gen__init__default__resumed__,
            await_end=__dc_gen__init__default__await_end__,
            await_done=__dc_gen__init__default__await_done__,
        ):
            self.by_label = by_label
            self.blocks = __dc_gen__init__factory__blocks__() if blocks is __dc_gen__HAS_DEFAULT_FACTORY__ else blocks
            self.preds = __dc_gen__init__factory__preds__() if preds is __dc_gen__HAS_DEFAULT_FACTORY__ else preds
            self.phi_home = __dc_gen__init__factory__phi_home__() if phi_home is __dc_gen__HAS_DEFAULT_FACTORY__ else phi_home
            self.typed_loop_phis = __dc_gen__init__factory__typed_loop_phis__() if typed_loop_phis is __dc_gen__HAS_DEFAULT_FACTORY__ else typed_loop_phis
            self.entry_states = __dc_gen__init__factory__entry_states__() if entry_states is __dc_gen__HAS_DEFAULT_FACTORY__ else entry_states
            self.joins = __dc_gen__init__factory__joins__() if joins is __dc_gen__HAS_DEFAULT_FACTORY__ else joins
            self.loops = __dc_gen__init__factory__loops__() if loops is __dc_gen__HAS_DEFAULT_FACTORY__ else loops
            self.loop_unprofiled_ints = __dc_gen__init__factory__loop_unprofiled_ints__() if loop_unprofiled_ints is __dc_gen__HAS_DEFAULT_FACTORY__ else loop_unprofiled_ints
            self.loop_members = __dc_gen__init__factory__loop_members__() if loop_members is __dc_gen__HAS_DEFAULT_FACTORY__ else loop_members
            self.loop_reentered = __dc_gen__init__factory__loop_reentered__() if loop_reentered is __dc_gen__HAS_DEFAULT_FACTORY__ else loop_reentered
            self.loop_number_locals = loop_number_locals
            self.handlers = __dc_gen__init__factory__handlers__() if handlers is __dc_gen__HAS_DEFAULT_FACTORY__ else handlers
            self.in_handler = in_handler
            self.no_frameless_attrs = __dc_gen__init__factory__no_frameless_attrs__() if no_frameless_attrs is __dc_gen__HAS_DEFAULT_FACTORY__ else no_frameless_attrs
            self.landings = __dc_gen__init__factory__landings__() if landings is __dc_gen__HAS_DEFAULT_FACTORY__ else landings
            self.landing_pop_except_offsets = __dc_gen__init__factory__landing_pop_except_offsets__() if landing_pop_except_offsets is __dc_gen__HAS_DEFAULT_FACTORY__ else landing_pop_except_offsets
            self.in_stopval_landing = in_stopval_landing
            self.landing_entries = __dc_gen__init__factory__landing_entries__() if landing_entries is __dc_gen__HAS_DEFAULT_FACTORY__ else landing_entries
            self.dispatch = dispatch
            self.dispatch_at = dispatch_at
            self.resumed = resumed
            self.await_end = await_end
            self.await_done = await_done

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'by_label',
                'blocks',
                'preds',
                'phi_home',
                'typed_loop_phis',
                'entry_states',
                'joins',
                'loops',
                'loop_unprofiled_ints',
                'loop_members',
                'loop_reentered',
                'loop_number_locals',
                'handlers',
                'in_handler',
                'no_frameless_attrs',
                'landings',
                'landing_pop_except_offsets',
                'in_stopval_landing',
                'landing_entries',
                'dispatch',
                'dispatch_at',
                'resumed',
                'await_end',
                'await_done',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.by_label)) is not None:
                parts.append(f"by_label={s}")
            if (s := __dc_gen__short_repr__(self.blocks)) is not None:
                parts.append(f"blocks={s}")
            if (s := __dc_gen__short_repr__(self.preds)) is not None:
                parts.append(f"preds={s}")
            if (s := __dc_gen__short_repr__(self.phi_home)) is not None:
                parts.append(f"phi_home={s}")
            if (s := __dc_gen__short_repr__(self.typed_loop_phis)) is not None:
                parts.append(f"typed_loop_phis={s}")
            if (s := __dc_gen__short_repr__(self.entry_states)) is not None:
                parts.append(f"entry_states={s}")
            if (s := __dc_gen__short_repr__(self.joins)) is not None:
                parts.append(f"joins={s}")
            if (s := __dc_gen__short_repr__(self.loops)) is not None:
                parts.append(f"loops={s}")
            if (s := __dc_gen__short_repr__(self.loop_unprofiled_ints)) is not None:
                parts.append(f"loop_unprofiled_ints={s}")
            if (s := __dc_gen__short_repr__(self.loop_members)) is not None:
                parts.append(f"loop_members={s}")
            if (s := __dc_gen__short_repr__(self.loop_reentered)) is not None:
                parts.append(f"loop_reentered={s}")
            if (s := __dc_gen__short_repr__(self.loop_number_locals)) is not None:
                parts.append(f"loop_number_locals={s}")
            if (s := __dc_gen__short_repr__(self.handlers)) is not None:
                parts.append(f"handlers={s}")
            parts.append(f"in_handler={self.in_handler!r}")
            if (s := __dc_gen__short_repr__(self.no_frameless_attrs)) is not None:
                parts.append(f"no_frameless_attrs={s}")
            if (s := __dc_gen__short_repr__(self.landings)) is not None:
                parts.append(f"landings={s}")
            if (s := __dc_gen__short_repr__(self.landing_pop_except_offsets)) is not None:
                parts.append(f"landing_pop_except_offsets={s}")
            parts.append(f"in_stopval_landing={self.in_stopval_landing!r}")
            if (s := __dc_gen__short_repr__(self.landing_entries)) is not None:
                parts.append(f"landing_entries={s}")
            if (s := __dc_gen__short_repr__(self.dispatch)) is not None:
                parts.append(f"dispatch={s}")
            if (s := __dc_gen__short_repr__(self.dispatch_at)) is not None:
                parts.append(f"dispatch_at={s}")
            parts.append(f"resumed={self.resumed!r}")
            if (s := __dc_gen__short_repr__(self.await_end)) is not None:
                parts.append(f"await_end={s}")
            parts.append(f"await_done={self.await_done!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='eceff5b610cfd6577c9a1d995d513e126830c36b',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('block', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('state', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), Fa"
            "lse), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.constants', '_Arrival'),
    ),
)
def _process_dataclass__eceff5b610cfd6577c9a1d995d513e126830c36b():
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
                    self.block == other.block and
                    self.state == other.state
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            block,
            state,
        ):
            self.block = block
            self.state = state

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'block',
                'state',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.block)) is not None:
                parts.append(f"block={s}")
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
    installer_sha1='0d34c1c7b1e283b5740dc5b4ebc11a41570834b7',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('arrivals', True, True, None, True, False, None, False, None), 'instance', 'factory',"
            " 'short'), (('stack_phis', True, True, None, True, False, None, False, None), 'instance', 'factory', 'shor"
            "t'), (('local_phis', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), ("
            "('live_phis', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('entry"
            "_locals', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('opened', "
            "True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('"
            "set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.constants', '_Join'),
    ),
)
def _process_dataclass__0d34c1c7b1e283b5740dc5b4ebc11a41570834b7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__opened__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__factory__arrivals__ = __dc_gen__spec__.fields[0].default_factory
        __dc_gen__init__factory__entry_locals__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__init__factory__live_phis__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__local_phis__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__init__factory__stack_phis__ = __dc_gen__spec__.fields[1].default_factory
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
                    self.arrivals == other.arrivals and
                    self.stack_phis == other.stack_phis and
                    self.local_phis == other.local_phis and
                    self.live_phis == other.live_phis and
                    self.entry_locals == other.entry_locals and
                    self.opened == other.opened
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            arrivals=__dc_gen__HAS_DEFAULT_FACTORY__,
            stack_phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            local_phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            live_phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            entry_locals=__dc_gen__HAS_DEFAULT_FACTORY__,
            opened=__dc_gen__init__default__opened__,
        ):
            self.arrivals = __dc_gen__init__factory__arrivals__() if arrivals is __dc_gen__HAS_DEFAULT_FACTORY__ else arrivals
            self.stack_phis = __dc_gen__init__factory__stack_phis__() if stack_phis is __dc_gen__HAS_DEFAULT_FACTORY__ else stack_phis
            self.local_phis = __dc_gen__init__factory__local_phis__() if local_phis is __dc_gen__HAS_DEFAULT_FACTORY__ else local_phis
            self.live_phis = __dc_gen__init__factory__live_phis__() if live_phis is __dc_gen__HAS_DEFAULT_FACTORY__ else live_phis
            self.entry_locals = __dc_gen__init__factory__entry_locals__() if entry_locals is __dc_gen__HAS_DEFAULT_FACTORY__ else entry_locals
            self.opened = opened

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'arrivals',
                'stack_phis',
                'local_phis',
                'live_phis',
                'entry_locals',
                'opened',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.arrivals)) is not None:
                parts.append(f"arrivals={s}")
            if (s := __dc_gen__short_repr__(self.stack_phis)) is not None:
                parts.append(f"stack_phis={s}")
            if (s := __dc_gen__short_repr__(self.local_phis)) is not None:
                parts.append(f"local_phis={s}")
            if (s := __dc_gen__short_repr__(self.live_phis)) is not None:
                parts.append(f"live_phis={s}")
            if (s := __dc_gen__short_repr__(self.entry_locals)) is not None:
                parts.append(f"entry_locals={s}")
            parts.append(f"opened={self.opened!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e614af824724a72b39be4444e313ed6b81110ac9',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('start', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('ops_mark', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "pins_mark', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('assumptio"
            "ns_mark', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('blocks_mark"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.graphemit', 'GraphMark'),
    ),
)
def _process_dataclass__e614af824724a72b39be4444e313ed6b81110ac9():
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
                    self.start == other.start and
                    self.ops_mark == other.ops_mark and
                    self.pins_mark == other.pins_mark and
                    self.assumptions_mark == other.assumptions_mark and
                    self.blocks_mark == other.blocks_mark
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('start', 'ops_mark', 'pins_mark', 'assumptions_mark', 'blocks_mark'))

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
                self.start,
                self.ops_mark,
                self.pins_mark,
                self.assumptions_mark,
                self.blocks_mark,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            start,
            ops_mark,
            pins_mark,
            assumptions_mark,
            blocks_mark,
        ):
            __dc_gen__object_setattr__(self, 'start', start)
            __dc_gen__object_setattr__(self, 'ops_mark', ops_mark)
            __dc_gen__object_setattr__(self, 'pins_mark', pins_mark)
            __dc_gen__object_setattr__(self, 'assumptions_mark', assumptions_mark)
            __dc_gen__object_setattr__(self, 'blocks_mark', blocks_mark)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'start',
                'ops_mark',
                'pins_mark',
                'assumptions_mark',
                'blocks_mark',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.start)) is not None:
                parts.append(f"start={s}")
            parts.append(f"ops_mark={self.ops_mark!r}")
            parts.append(f"pins_mark={self.pins_mark!r}")
            parts.append(f"assumptions_mark={self.assumptions_mark!r}")
            parts.append(f"blocks_mark={self.blocks_mark!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dcb571e3ce71f717db1a35168c41b105c8487849',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('max_bound_params', True, True, None, True, True, None, False, None), 'instance', 'valu"
            "e', False), (('max_inline_depth', True, True, None, True, True, None, False, None), 'instance', 'value', F"
            "alse), (('max_inline_depth_virtual', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False), (('virtual_arg_extra_depth_instrs', True, True, None, True, True, None, False, None), 'instance'"
            ", 'value', False), (('max_inline_instrs', True, True, None, True, True, None, False, None), 'instance', 'v"
            "alue', False), (('max_inline_instrs_loop', True, True, None, True, True, None, False, None), 'instance', '"
            "value', False), (('max_inline_instrs_nested_loop', True, True, None, True, True, None, False, None), 'inst"
            "ance', 'value', False), (('nested_loop_caller_max_instrs', True, True, None, True, True, None, False, None"
            "), 'instance', 'value', False), (('max_inline_instrs_virtual', True, True, None, True, True, None, False, "
            "None), 'instance', 'value', False), (('max_inline_instrs_wrapper', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', False), (('max_inline_soft_instrs', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'value', False), (('max_inline_lifted_ops', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'value', False), (('max_inline_lifted_ops_loop', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', False), (('max_inline_lifted_ops_nested_loop', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'value', False), (('max_inline_lifted_ops_virtual', True, True, N"
            "one, True, True, None, False, None), 'instance', 'value', False), (('tiny_inline_instrs', True, True, None"
            ", True, True, None, False, None), 'instance', 'value', False), (('tiny_inline_lifted_ops', True, True, Non"
            "e, True, True, None, False, None), 'instance', 'value', False), (('tiny_inline_eff_ops', True, True, None,"
            " True, True, None, False, None), 'instance', 'value', False), (('max_total_spliced_ops_straight', True, Tr"
            "ue, None, True, True, None, False, None), 'instance', 'value', False), (('max_total_spliced_ops_loop', Tru"
            "e, True, None, True, True, None, False, None), 'instance', 'value', False), (('virtual_arg_budget_max_eff_"
            "ops', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('virtual_arg_budget"
            "_bonus_straight', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('virtua"
            "l_arg_budget_bonus_loop', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('virtual_arg_callout_max_eff_ops', True, True, None, True, True, None, False, None), 'instance', 'value',"
            " False), (('max_unconditional_callouts', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False), (('max_mono_callouts', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False), (('max_conditional_callouts', True, True, None, True, True, None, False, None), 'instance', 'val"
            "ue', False), (('max_loop_callouts', True, True, None, True, True, None, False, None), 'instance', 'value',"
            " False), (('max_varargs_wrapper_ops', True, True, None, True, True, None, False, None), 'instance', 'value"
            "', False), (('enable_value_ranking', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False), (('retract_overshoot_factor_num', True, True, None, True, True, None, False, None), 'instance', "
            "'value', False), (('retract_overshoot_factor_den', True, True, None, True, True, None, False, None), 'inst"
            "ance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (Fal"
            "se,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.inliningstate', 'InliningConfig'),
    ),
)
def _process_dataclass__dcb571e3ce71f717db1a35168c41b105c8487849():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__enable_value_ranking__ = __dc_gen__spec__.fields[29].default
        __dc_gen__init__default__max_bound_params__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__max_conditional_callouts__ = __dc_gen__spec__.fields[26].default
        __dc_gen__init__default__max_inline_depth__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__max_inline_depth_virtual__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__max_inline_instrs__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__max_inline_instrs_loop__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__max_inline_instrs_nested_loop__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__max_inline_instrs_virtual__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__max_inline_instrs_wrapper__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__max_inline_lifted_ops__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__max_inline_lifted_ops_loop__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__max_inline_lifted_ops_nested_loop__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__max_inline_lifted_ops_virtual__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__max_inline_soft_instrs__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__max_loop_callouts__ = __dc_gen__spec__.fields[27].default
        __dc_gen__init__default__max_mono_callouts__ = __dc_gen__spec__.fields[25].default
        __dc_gen__init__default__max_total_spliced_ops_loop__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__max_total_spliced_ops_straight__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__max_unconditional_callouts__ = __dc_gen__spec__.fields[24].default
        __dc_gen__init__default__max_varargs_wrapper_ops__ = __dc_gen__spec__.fields[28].default
        __dc_gen__init__default__nested_loop_caller_max_instrs__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__retract_overshoot_factor_den__ = __dc_gen__spec__.fields[31].default
        __dc_gen__init__default__retract_overshoot_factor_num__ = __dc_gen__spec__.fields[30].default
        __dc_gen__init__default__tiny_inline_eff_ops__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__tiny_inline_instrs__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__tiny_inline_lifted_ops__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__virtual_arg_budget_bonus_loop__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__virtual_arg_budget_bonus_straight__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__virtual_arg_budget_max_eff_ops__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__virtual_arg_callout_max_eff_ops__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__default__virtual_arg_extra_depth_instrs__ = __dc_gen__spec__.fields[3].default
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
                    self.max_bound_params == other.max_bound_params and
                    self.max_inline_depth == other.max_inline_depth and
                    self.max_inline_depth_virtual == other.max_inline_depth_virtual and
                    self.virtual_arg_extra_depth_instrs == other.virtual_arg_extra_depth_instrs and
                    self.max_inline_instrs == other.max_inline_instrs and
                    self.max_inline_instrs_loop == other.max_inline_instrs_loop and
                    self.max_inline_instrs_nested_loop == other.max_inline_instrs_nested_loop and
                    self.nested_loop_caller_max_instrs == other.nested_loop_caller_max_instrs and
                    self.max_inline_instrs_virtual == other.max_inline_instrs_virtual and
                    self.max_inline_instrs_wrapper == other.max_inline_instrs_wrapper and
                    self.max_inline_soft_instrs == other.max_inline_soft_instrs and
                    self.max_inline_lifted_ops == other.max_inline_lifted_ops and
                    self.max_inline_lifted_ops_loop == other.max_inline_lifted_ops_loop and
                    self.max_inline_lifted_ops_nested_loop == other.max_inline_lifted_ops_nested_loop and
                    self.max_inline_lifted_ops_virtual == other.max_inline_lifted_ops_virtual and
                    self.tiny_inline_instrs == other.tiny_inline_instrs and
                    self.tiny_inline_lifted_ops == other.tiny_inline_lifted_ops and
                    self.tiny_inline_eff_ops == other.tiny_inline_eff_ops and
                    self.max_total_spliced_ops_straight == other.max_total_spliced_ops_straight and
                    self.max_total_spliced_ops_loop == other.max_total_spliced_ops_loop and
                    self.virtual_arg_budget_max_eff_ops == other.virtual_arg_budget_max_eff_ops and
                    self.virtual_arg_budget_bonus_straight == other.virtual_arg_budget_bonus_straight and
                    self.virtual_arg_budget_bonus_loop == other.virtual_arg_budget_bonus_loop and
                    self.virtual_arg_callout_max_eff_ops == other.virtual_arg_callout_max_eff_ops and
                    self.max_unconditional_callouts == other.max_unconditional_callouts and
                    self.max_mono_callouts == other.max_mono_callouts and
                    self.max_conditional_callouts == other.max_conditional_callouts and
                    self.max_loop_callouts == other.max_loop_callouts and
                    self.max_varargs_wrapper_ops == other.max_varargs_wrapper_ops and
                    self.enable_value_ranking == other.enable_value_ranking and
                    self.retract_overshoot_factor_num == other.retract_overshoot_factor_num and
                    self.retract_overshoot_factor_den == other.retract_overshoot_factor_den
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('max_bound_params', 'max_inline_depth', 'max_inline_depth_virtual', 'virtual_arg_extra_depth_instrs', 'max_inline_instrs', 'max_inline_instrs_loop', 'max_inline_instrs_nested_loop', 'nested_loop_caller_max_instrs', 'max_inline_instrs_virtual', 'max_inline_instrs_wrapper', 'max_inline_soft_instrs', 'max_inline_lifted_ops', 'max_inline_lifted_ops_loop', 'max_inline_lifted_ops_nested_loop', 'max_inline_lifted_ops_virtual', 'tiny_inline_instrs', 'tiny_inline_lifted_ops', 'tiny_inline_eff_ops', 'max_total_spliced_ops_straight', 'max_total_spliced_ops_loop', 'virtual_arg_budget_max_eff_ops', 'virtual_arg_budget_bonus_straight', 'virtual_arg_budget_bonus_loop', 'virtual_arg_callout_max_eff_ops', 'max_unconditional_callouts', 'max_mono_callouts', 'max_conditional_callouts', 'max_loop_callouts', 'max_varargs_wrapper_ops', 'enable_value_ranking', 'retract_overshoot_factor_num', 'retract_overshoot_factor_den'))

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
                self.max_bound_params,
                self.max_inline_depth,
                self.max_inline_depth_virtual,
                self.virtual_arg_extra_depth_instrs,
                self.max_inline_instrs,
                self.max_inline_instrs_loop,
                self.max_inline_instrs_nested_loop,
                self.nested_loop_caller_max_instrs,
                self.max_inline_instrs_virtual,
                self.max_inline_instrs_wrapper,
                self.max_inline_soft_instrs,
                self.max_inline_lifted_ops,
                self.max_inline_lifted_ops_loop,
                self.max_inline_lifted_ops_nested_loop,
                self.max_inline_lifted_ops_virtual,
                self.tiny_inline_instrs,
                self.tiny_inline_lifted_ops,
                self.tiny_inline_eff_ops,
                self.max_total_spliced_ops_straight,
                self.max_total_spliced_ops_loop,
                self.virtual_arg_budget_max_eff_ops,
                self.virtual_arg_budget_bonus_straight,
                self.virtual_arg_budget_bonus_loop,
                self.virtual_arg_callout_max_eff_ops,
                self.max_unconditional_callouts,
                self.max_mono_callouts,
                self.max_conditional_callouts,
                self.max_loop_callouts,
                self.max_varargs_wrapper_ops,
                self.enable_value_ranking,
                self.retract_overshoot_factor_num,
                self.retract_overshoot_factor_den,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            max_bound_params=__dc_gen__init__default__max_bound_params__,
            max_inline_depth=__dc_gen__init__default__max_inline_depth__,
            max_inline_depth_virtual=__dc_gen__init__default__max_inline_depth_virtual__,
            virtual_arg_extra_depth_instrs=__dc_gen__init__default__virtual_arg_extra_depth_instrs__,
            max_inline_instrs=__dc_gen__init__default__max_inline_instrs__,
            max_inline_instrs_loop=__dc_gen__init__default__max_inline_instrs_loop__,
            max_inline_instrs_nested_loop=__dc_gen__init__default__max_inline_instrs_nested_loop__,
            nested_loop_caller_max_instrs=__dc_gen__init__default__nested_loop_caller_max_instrs__,
            max_inline_instrs_virtual=__dc_gen__init__default__max_inline_instrs_virtual__,
            max_inline_instrs_wrapper=__dc_gen__init__default__max_inline_instrs_wrapper__,
            max_inline_soft_instrs=__dc_gen__init__default__max_inline_soft_instrs__,
            max_inline_lifted_ops=__dc_gen__init__default__max_inline_lifted_ops__,
            max_inline_lifted_ops_loop=__dc_gen__init__default__max_inline_lifted_ops_loop__,
            max_inline_lifted_ops_nested_loop=__dc_gen__init__default__max_inline_lifted_ops_nested_loop__,
            max_inline_lifted_ops_virtual=__dc_gen__init__default__max_inline_lifted_ops_virtual__,
            tiny_inline_instrs=__dc_gen__init__default__tiny_inline_instrs__,
            tiny_inline_lifted_ops=__dc_gen__init__default__tiny_inline_lifted_ops__,
            tiny_inline_eff_ops=__dc_gen__init__default__tiny_inline_eff_ops__,
            max_total_spliced_ops_straight=__dc_gen__init__default__max_total_spliced_ops_straight__,
            max_total_spliced_ops_loop=__dc_gen__init__default__max_total_spliced_ops_loop__,
            virtual_arg_budget_max_eff_ops=__dc_gen__init__default__virtual_arg_budget_max_eff_ops__,
            virtual_arg_budget_bonus_straight=__dc_gen__init__default__virtual_arg_budget_bonus_straight__,
            virtual_arg_budget_bonus_loop=__dc_gen__init__default__virtual_arg_budget_bonus_loop__,
            virtual_arg_callout_max_eff_ops=__dc_gen__init__default__virtual_arg_callout_max_eff_ops__,
            max_unconditional_callouts=__dc_gen__init__default__max_unconditional_callouts__,
            max_mono_callouts=__dc_gen__init__default__max_mono_callouts__,
            max_conditional_callouts=__dc_gen__init__default__max_conditional_callouts__,
            max_loop_callouts=__dc_gen__init__default__max_loop_callouts__,
            max_varargs_wrapper_ops=__dc_gen__init__default__max_varargs_wrapper_ops__,
            enable_value_ranking=__dc_gen__init__default__enable_value_ranking__,
            retract_overshoot_factor_num=__dc_gen__init__default__retract_overshoot_factor_num__,
            retract_overshoot_factor_den=__dc_gen__init__default__retract_overshoot_factor_den__,
        ):
            __dc_gen__object_setattr__(self, 'max_bound_params', max_bound_params)
            __dc_gen__object_setattr__(self, 'max_inline_depth', max_inline_depth)
            __dc_gen__object_setattr__(self, 'max_inline_depth_virtual', max_inline_depth_virtual)
            __dc_gen__object_setattr__(self, 'virtual_arg_extra_depth_instrs', virtual_arg_extra_depth_instrs)
            __dc_gen__object_setattr__(self, 'max_inline_instrs', max_inline_instrs)
            __dc_gen__object_setattr__(self, 'max_inline_instrs_loop', max_inline_instrs_loop)
            __dc_gen__object_setattr__(self, 'max_inline_instrs_nested_loop', max_inline_instrs_nested_loop)
            __dc_gen__object_setattr__(self, 'nested_loop_caller_max_instrs', nested_loop_caller_max_instrs)
            __dc_gen__object_setattr__(self, 'max_inline_instrs_virtual', max_inline_instrs_virtual)
            __dc_gen__object_setattr__(self, 'max_inline_instrs_wrapper', max_inline_instrs_wrapper)
            __dc_gen__object_setattr__(self, 'max_inline_soft_instrs', max_inline_soft_instrs)
            __dc_gen__object_setattr__(self, 'max_inline_lifted_ops', max_inline_lifted_ops)
            __dc_gen__object_setattr__(self, 'max_inline_lifted_ops_loop', max_inline_lifted_ops_loop)
            __dc_gen__object_setattr__(self, 'max_inline_lifted_ops_nested_loop', max_inline_lifted_ops_nested_loop)
            __dc_gen__object_setattr__(self, 'max_inline_lifted_ops_virtual', max_inline_lifted_ops_virtual)
            __dc_gen__object_setattr__(self, 'tiny_inline_instrs', tiny_inline_instrs)
            __dc_gen__object_setattr__(self, 'tiny_inline_lifted_ops', tiny_inline_lifted_ops)
            __dc_gen__object_setattr__(self, 'tiny_inline_eff_ops', tiny_inline_eff_ops)
            __dc_gen__object_setattr__(self, 'max_total_spliced_ops_straight', max_total_spliced_ops_straight)
            __dc_gen__object_setattr__(self, 'max_total_spliced_ops_loop', max_total_spliced_ops_loop)
            __dc_gen__object_setattr__(self, 'virtual_arg_budget_max_eff_ops', virtual_arg_budget_max_eff_ops)
            __dc_gen__object_setattr__(self, 'virtual_arg_budget_bonus_straight', virtual_arg_budget_bonus_straight)
            __dc_gen__object_setattr__(self, 'virtual_arg_budget_bonus_loop', virtual_arg_budget_bonus_loop)
            __dc_gen__object_setattr__(self, 'virtual_arg_callout_max_eff_ops', virtual_arg_callout_max_eff_ops)
            __dc_gen__object_setattr__(self, 'max_unconditional_callouts', max_unconditional_callouts)
            __dc_gen__object_setattr__(self, 'max_mono_callouts', max_mono_callouts)
            __dc_gen__object_setattr__(self, 'max_conditional_callouts', max_conditional_callouts)
            __dc_gen__object_setattr__(self, 'max_loop_callouts', max_loop_callouts)
            __dc_gen__object_setattr__(self, 'max_varargs_wrapper_ops', max_varargs_wrapper_ops)
            __dc_gen__object_setattr__(self, 'enable_value_ranking', enable_value_ranking)
            __dc_gen__object_setattr__(self, 'retract_overshoot_factor_num', retract_overshoot_factor_num)
            __dc_gen__object_setattr__(self, 'retract_overshoot_factor_den', retract_overshoot_factor_den)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'max_bound_params',
                'max_inline_depth',
                'max_inline_depth_virtual',
                'virtual_arg_extra_depth_instrs',
                'max_inline_instrs',
                'max_inline_instrs_loop',
                'max_inline_instrs_nested_loop',
                'nested_loop_caller_max_instrs',
                'max_inline_instrs_virtual',
                'max_inline_instrs_wrapper',
                'max_inline_soft_instrs',
                'max_inline_lifted_ops',
                'max_inline_lifted_ops_loop',
                'max_inline_lifted_ops_nested_loop',
                'max_inline_lifted_ops_virtual',
                'tiny_inline_instrs',
                'tiny_inline_lifted_ops',
                'tiny_inline_eff_ops',
                'max_total_spliced_ops_straight',
                'max_total_spliced_ops_loop',
                'virtual_arg_budget_max_eff_ops',
                'virtual_arg_budget_bonus_straight',
                'virtual_arg_budget_bonus_loop',
                'virtual_arg_callout_max_eff_ops',
                'max_unconditional_callouts',
                'max_mono_callouts',
                'max_conditional_callouts',
                'max_loop_callouts',
                'max_varargs_wrapper_ops',
                'enable_value_ranking',
                'retract_overshoot_factor_num',
                'retract_overshoot_factor_den',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"max_bound_params={self.max_bound_params!r}, "
                f"max_inline_depth={self.max_inline_depth!r}, "
                f"max_inline_depth_virtual={self.max_inline_depth_virtual!r}, "
                f"virtual_arg_extra_depth_instrs={self.virtual_arg_extra_depth_instrs!r}, "
                f"max_inline_instrs={self.max_inline_instrs!r}, "
                f"max_inline_instrs_loop={self.max_inline_instrs_loop!r}, "
                f"max_inline_instrs_nested_loop={self.max_inline_instrs_nested_loop!r}, "
                f"nested_loop_caller_max_instrs={self.nested_loop_caller_max_instrs!r}, "
                f"max_inline_instrs_virtual={self.max_inline_instrs_virtual!r}, "
                f"max_inline_instrs_wrapper={self.max_inline_instrs_wrapper!r}, "
                f"max_inline_soft_instrs={self.max_inline_soft_instrs!r}, "
                f"max_inline_lifted_ops={self.max_inline_lifted_ops!r}, "
                f"max_inline_lifted_ops_loop={self.max_inline_lifted_ops_loop!r}, "
                f"max_inline_lifted_ops_nested_loop={self.max_inline_lifted_ops_nested_loop!r}, "
                f"max_inline_lifted_ops_virtual={self.max_inline_lifted_ops_virtual!r}, "
                f"tiny_inline_instrs={self.tiny_inline_instrs!r}, "
                f"tiny_inline_lifted_ops={self.tiny_inline_lifted_ops!r}, "
                f"tiny_inline_eff_ops={self.tiny_inline_eff_ops!r}, "
                f"max_total_spliced_ops_straight={self.max_total_spliced_ops_straight!r}, "
                f"max_total_spliced_ops_loop={self.max_total_spliced_ops_loop!r}, "
                f"virtual_arg_budget_max_eff_ops={self.virtual_arg_budget_max_eff_ops!r}, "
                f"virtual_arg_budget_bonus_straight={self.virtual_arg_budget_bonus_straight!r}, "
                f"virtual_arg_budget_bonus_loop={self.virtual_arg_budget_bonus_loop!r}, "
                f"virtual_arg_callout_max_eff_ops={self.virtual_arg_callout_max_eff_ops!r}, "
                f"max_unconditional_callouts={self.max_unconditional_callouts!r}, "
                f"max_mono_callouts={self.max_mono_callouts!r}, "
                f"max_conditional_callouts={self.max_conditional_callouts!r}, "
                f"max_loop_callouts={self.max_loop_callouts!r}, "
                f"max_varargs_wrapper_ops={self.max_varargs_wrapper_ops!r}, "
                f"enable_value_ranking={self.enable_value_ranking!r}, "
                f"retract_overshoot_factor_num={self.retract_overshoot_factor_num!r}, "
                f"retract_overshoot_factor_den={self.retract_overshoot_factor_den!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='68f9a46334e6c7e224a066a92c2d918a671e6163',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, True, False, None, False, False, False, False"
            ", False, False), ((('fresh_varkw_dicts', True, True, None, True, False, None, False, None), 'instance', 'f"
            "actory', 'short'), (('local_funcs', True, True, None, True, False, None, False, None), 'instance', 'factor"
            "y', 'short'), (('local_genexprs', True, True, None, True, False, None, False, None), 'instance', 'factory'"
            ", 'short'), (('range_args', True, True, None, True, False, None, False, None), 'instance', 'factory', 'sho"
            "rt'), (('callee_plans', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short')"
            ", (('decoded_callees', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'),"
            " (('budget', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('caller_i"
            "nstrs', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('caller_has_loop"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('site_loop_depth', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('site_cond_depth', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('site_plans', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('unvisited_reserved', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('spliced_records', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'factory', 'short')), False), ((False,), (), ('set_"
            "none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.inliningstate', 'InliningState'),
    ),
)
def _process_dataclass__68f9a46334e6c7e224a066a92c2d918a671e6163():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__caller_has_loop__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__caller_instrs__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__factory__budget__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__callee_plans__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__init__factory__decoded_callees__ = __dc_gen__spec__.fields[5].default_factory
        __dc_gen__init__factory__fresh_varkw_dicts__ = __dc_gen__spec__.fields[0].default_factory
        __dc_gen__init__factory__local_funcs__ = __dc_gen__spec__.fields[1].default_factory
        __dc_gen__init__factory__local_genexprs__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__init__factory__range_args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__site_cond_depth__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory__site_loop_depth__ = __dc_gen__spec__.fields[9].default_factory
        __dc_gen__init__factory__site_plans__ = __dc_gen__spec__.fields[11].default_factory
        __dc_gen__init__factory__spliced_records__ = __dc_gen__spec__.fields[13].default_factory
        __dc_gen__init__factory__unvisited_reserved__ = __dc_gen__spec__.fields[12].default_factory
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
                    self.fresh_varkw_dicts == other.fresh_varkw_dicts and
                    self.local_funcs == other.local_funcs and
                    self.local_genexprs == other.local_genexprs and
                    self.range_args == other.range_args and
                    self.callee_plans == other.callee_plans and
                    self.decoded_callees == other.decoded_callees and
                    self.budget == other.budget and
                    self.caller_instrs == other.caller_instrs and
                    self.caller_has_loop == other.caller_has_loop and
                    self.site_loop_depth == other.site_loop_depth and
                    self.site_cond_depth == other.site_cond_depth and
                    self.site_plans == other.site_plans and
                    self.unvisited_reserved == other.unvisited_reserved and
                    self.spliced_records == other.spliced_records
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            fresh_varkw_dicts=__dc_gen__HAS_DEFAULT_FACTORY__,
            local_funcs=__dc_gen__HAS_DEFAULT_FACTORY__,
            local_genexprs=__dc_gen__HAS_DEFAULT_FACTORY__,
            range_args=__dc_gen__HAS_DEFAULT_FACTORY__,
            callee_plans=__dc_gen__HAS_DEFAULT_FACTORY__,
            decoded_callees=__dc_gen__HAS_DEFAULT_FACTORY__,
            budget=__dc_gen__HAS_DEFAULT_FACTORY__,
            caller_instrs=__dc_gen__init__default__caller_instrs__,
            caller_has_loop=__dc_gen__init__default__caller_has_loop__,
            site_loop_depth=__dc_gen__HAS_DEFAULT_FACTORY__,
            site_cond_depth=__dc_gen__HAS_DEFAULT_FACTORY__,
            site_plans=__dc_gen__HAS_DEFAULT_FACTORY__,
            unvisited_reserved=__dc_gen__HAS_DEFAULT_FACTORY__,
            spliced_records=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.fresh_varkw_dicts = __dc_gen__init__factory__fresh_varkw_dicts__() if fresh_varkw_dicts is __dc_gen__HAS_DEFAULT_FACTORY__ else fresh_varkw_dicts
            self.local_funcs = __dc_gen__init__factory__local_funcs__() if local_funcs is __dc_gen__HAS_DEFAULT_FACTORY__ else local_funcs
            self.local_genexprs = __dc_gen__init__factory__local_genexprs__() if local_genexprs is __dc_gen__HAS_DEFAULT_FACTORY__ else local_genexprs
            self.range_args = __dc_gen__init__factory__range_args__() if range_args is __dc_gen__HAS_DEFAULT_FACTORY__ else range_args
            self.callee_plans = __dc_gen__init__factory__callee_plans__() if callee_plans is __dc_gen__HAS_DEFAULT_FACTORY__ else callee_plans
            self.decoded_callees = __dc_gen__init__factory__decoded_callees__() if decoded_callees is __dc_gen__HAS_DEFAULT_FACTORY__ else decoded_callees
            self.budget = __dc_gen__init__factory__budget__() if budget is __dc_gen__HAS_DEFAULT_FACTORY__ else budget
            self.caller_instrs = caller_instrs
            self.caller_has_loop = caller_has_loop
            self.site_loop_depth = __dc_gen__init__factory__site_loop_depth__() if site_loop_depth is __dc_gen__HAS_DEFAULT_FACTORY__ else site_loop_depth
            self.site_cond_depth = __dc_gen__init__factory__site_cond_depth__() if site_cond_depth is __dc_gen__HAS_DEFAULT_FACTORY__ else site_cond_depth
            self.site_plans = __dc_gen__init__factory__site_plans__() if site_plans is __dc_gen__HAS_DEFAULT_FACTORY__ else site_plans
            self.unvisited_reserved = __dc_gen__init__factory__unvisited_reserved__() if unvisited_reserved is __dc_gen__HAS_DEFAULT_FACTORY__ else unvisited_reserved
            self.spliced_records = __dc_gen__init__factory__spliced_records__() if spliced_records is __dc_gen__HAS_DEFAULT_FACTORY__ else spliced_records

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'fresh_varkw_dicts',
                'local_funcs',
                'local_genexprs',
                'range_args',
                'callee_plans',
                'decoded_callees',
                'budget',
                'caller_instrs',
                'caller_has_loop',
                'site_loop_depth',
                'site_cond_depth',
                'site_plans',
                'unvisited_reserved',
                'spliced_records',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.fresh_varkw_dicts)) is not None:
                parts.append(f"fresh_varkw_dicts={s}")
            if (s := __dc_gen__short_repr__(self.local_funcs)) is not None:
                parts.append(f"local_funcs={s}")
            if (s := __dc_gen__short_repr__(self.local_genexprs)) is not None:
                parts.append(f"local_genexprs={s}")
            if (s := __dc_gen__short_repr__(self.range_args)) is not None:
                parts.append(f"range_args={s}")
            if (s := __dc_gen__short_repr__(self.callee_plans)) is not None:
                parts.append(f"callee_plans={s}")
            if (s := __dc_gen__short_repr__(self.decoded_callees)) is not None:
                parts.append(f"decoded_callees={s}")
            parts.append(f"budget={self.budget!r}")
            parts.append(f"caller_instrs={self.caller_instrs!r}")
            parts.append(f"caller_has_loop={self.caller_has_loop!r}")
            if (s := __dc_gen__short_repr__(self.site_loop_depth)) is not None:
                parts.append(f"site_loop_depth={s}")
            if (s := __dc_gen__short_repr__(self.site_cond_depth)) is not None:
                parts.append(f"site_cond_depth={s}")
            if (s := __dc_gen__short_repr__(self.site_plans)) is not None:
                parts.append(f"site_plans={s}")
            if (s := __dc_gen__short_repr__(self.unvisited_reserved)) is not None:
                parts.append(f"unvisited_reserved={s}")
            if (s := __dc_gen__short_repr__(self.spliced_records)) is not None:
                parts.append(f"spliced_records={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='011e321de1718eb29ff240a607f82da973dd8118',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('ops', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ",), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), "
            "(None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.inliningstate', 'SpliceBudget'),
    ),
)
def _process_dataclass__011e321de1718eb29ff240a607f82da973dd8118():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__ops__ = __dc_gen__spec__.fields[0].default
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
                    self.ops == other.ops
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            ops=__dc_gen__init__default__ops__,
        ):
            self.ops = ops

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ops',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ops={self.ops!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='39ccf7ddb1465ce3c9dd07d97fcadc2e1e4c1ba2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('loop_depth', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'cond_depth', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('is_virt"
            "ual_or_ctor', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('est_ops"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('rank', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('reserved_ops', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False,"
            " False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.inliningstate', 'SpliceSitePlan'),
    ),
)
def _process_dataclass__39ccf7ddb1465ce3c9dd07d97fcadc2e1e4c1ba2():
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
                    self.is_virtual_or_ctor == other.is_virtual_or_ctor and
                    self.est_ops == other.est_ops and
                    self.rank == other.rank and
                    self.reserved_ops == other.reserved_ops
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('offset', 'loop_depth', 'cond_depth', 'is_virtual_or_ctor', 'est_ops', 'rank', 'reserved_ops'))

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
                self.is_virtual_or_ctor,
                self.est_ops,
                self.rank,
                self.reserved_ops,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
            loop_depth,
            cond_depth,
            is_virtual_or_ctor,
            est_ops,
            rank,
            reserved_ops,
        ):
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'loop_depth', loop_depth)
            __dc_gen__object_setattr__(self, 'cond_depth', cond_depth)
            __dc_gen__object_setattr__(self, 'is_virtual_or_ctor', is_virtual_or_ctor)
            __dc_gen__object_setattr__(self, 'est_ops', est_ops)
            __dc_gen__object_setattr__(self, 'rank', rank)
            __dc_gen__object_setattr__(self, 'reserved_ops', reserved_ops)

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
                'is_virtual_or_ctor',
                'est_ops',
                'rank',
                'reserved_ops',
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
                f"is_virtual_or_ctor={self.is_virtual_or_ctor!r}, "
                f"est_ops={self.est_ops!r}, "
                f"rank={self.rank!r}, "
                f"reserved_ops={self.reserved_ops!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8d40adcd8719e5b6d2acffc43c479ae7806d3c3b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('plan_callee', True, True, None, True, True, None, False, None), 'instance', 'value', '"
            "or_none'), (('runnable', True, True, None, True, True, None, False, None), 'instance', 'value', 'or_none')"
            ", (('calls_python', True, True, None, True, True, None, False, None), 'instance', 'value', 'or_none'), (('"
            "check_abort', True, True, None, True, True, None, False, None), 'instance', 'value', 'or_none'), (('framel"
            "ess_cache', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('unboxed_si"
            "g_cache', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('unboxed_shap"
            "es', True, True, None, True, True, None, False, None), 'instance', 'value', 'short')), False), ((False,), "
            "(), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.inputs', 'LiftCallbacks'),
    ),
)
def _process_dataclass__8d40adcd8719e5b6d2acffc43c479ae7806d3c3b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__calls_python__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__check_abort__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__frameless_cache__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__plan_callee__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__runnable__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__unboxed_shapes__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__unboxed_sig_cache__ = __dc_gen__spec__.fields[5].default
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
                    self.plan_callee == other.plan_callee and
                    self.runnable == other.runnable and
                    self.calls_python == other.calls_python and
                    self.check_abort == other.check_abort and
                    self.frameless_cache == other.frameless_cache and
                    self.unboxed_sig_cache == other.unboxed_sig_cache and
                    self.unboxed_shapes == other.unboxed_shapes
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('plan_callee', 'runnable', 'calls_python', 'check_abort', 'frameless_cache', 'unboxed_sig_cache', 'unboxed_shapes'))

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
                self.plan_callee,
                self.runnable,
                self.calls_python,
                self.check_abort,
                self.frameless_cache,
                self.unboxed_sig_cache,
                self.unboxed_shapes,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            plan_callee=__dc_gen__init__default__plan_callee__,
            runnable=__dc_gen__init__default__runnable__,
            calls_python=__dc_gen__init__default__calls_python__,
            check_abort=__dc_gen__init__default__check_abort__,
            frameless_cache=__dc_gen__init__default__frameless_cache__,
            unboxed_sig_cache=__dc_gen__init__default__unboxed_sig_cache__,
            unboxed_shapes=__dc_gen__init__default__unboxed_shapes__,
        ):
            __dc_gen__object_setattr__(self, 'plan_callee', plan_callee)
            __dc_gen__object_setattr__(self, 'runnable', runnable)
            __dc_gen__object_setattr__(self, 'calls_python', calls_python)
            __dc_gen__object_setattr__(self, 'check_abort', check_abort)
            __dc_gen__object_setattr__(self, 'frameless_cache', frameless_cache)
            __dc_gen__object_setattr__(self, 'unboxed_sig_cache', unboxed_sig_cache)
            __dc_gen__object_setattr__(self, 'unboxed_shapes', unboxed_shapes)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'plan_callee',
                'runnable',
                'calls_python',
                'check_abort',
                'frameless_cache',
                'unboxed_sig_cache',
                'unboxed_shapes',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (v := self.plan_callee) is not None:
                parts.append(f"plan_callee={v!r}")
            if (v := self.runnable) is not None:
                parts.append(f"runnable={v!r}")
            if (v := self.calls_python) is not None:
                parts.append(f"calls_python={v!r}")
            if (v := self.check_abort) is not None:
                parts.append(f"check_abort={v!r}")
            if (s := __dc_gen__short_repr__(self.frameless_cache)) is not None:
                parts.append(f"frameless_cache={s}")
            if (s := __dc_gen__short_repr__(self.unboxed_sig_cache)) is not None:
                parts.append(f"unboxed_sig_cache={s}")
            if (s := __dc_gen__short_repr__(self.unboxed_shapes)) is not None:
                parts.append(f"unboxed_shapes={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6e76ee67e57eb3557d98768329a2713792294e9d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('observed', True, True, None, True, True, None, False, None), 'instance', 'value', Fals"
            "e), (('dicts', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('watched"
            "', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('speculates', True, Tr"
            "ue, None, True, True, None, False, None), 'instance', 'value', False), (('direct_entries', True, True, Non"
            "e, True, True, None, False, None), 'instance', 'value', False), (('allow_instrumented', True, True, None, "
            "True, True, None, False, None), 'instance', 'value', False), (('inlining', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', 'short'), (('no_splice', True, True, None, True, True, None, False"
            ", None), 'instance', 'value', 'short')), False), ((False,), (), ('add',), (False, False), ((), (), False, "
            "False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.inputs', 'LiftEnvironment'),
    ),
)
def _process_dataclass__6e76ee67e57eb3557d98768329a2713792294e9d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__allow_instrumented__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__dicts__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__direct_entries__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__inlining__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__no_splice__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__speculates__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__watched__ = __dc_gen__spec__.fields[2].default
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
                    self.observed == other.observed and
                    self.dicts == other.dicts and
                    self.watched == other.watched and
                    self.speculates == other.speculates and
                    self.direct_entries == other.direct_entries and
                    self.allow_instrumented == other.allow_instrumented and
                    self.inlining == other.inlining and
                    self.no_splice == other.no_splice
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('observed', 'dicts', 'watched', 'speculates', 'direct_entries', 'allow_instrumented', 'inlining', 'no_splice'))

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
                self.observed,
                self.dicts,
                self.watched,
                self.speculates,
                self.direct_entries,
                self.allow_instrumented,
                self.inlining,
                self.no_splice,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            observed=__dc_gen__init__default__observed__,
            dicts=__dc_gen__init__default__dicts__,
            watched=__dc_gen__init__default__watched__,
            speculates=__dc_gen__init__default__speculates__,
            direct_entries=__dc_gen__init__default__direct_entries__,
            allow_instrumented=__dc_gen__init__default__allow_instrumented__,
            inlining=__dc_gen__init__default__inlining__,
            no_splice=__dc_gen__init__default__no_splice__,
        ):
            __dc_gen__object_setattr__(self, 'observed', observed)
            __dc_gen__object_setattr__(self, 'dicts', dicts)
            __dc_gen__object_setattr__(self, 'watched', watched)
            __dc_gen__object_setattr__(self, 'speculates', speculates)
            __dc_gen__object_setattr__(self, 'direct_entries', direct_entries)
            __dc_gen__object_setattr__(self, 'allow_instrumented', allow_instrumented)
            __dc_gen__object_setattr__(self, 'inlining', inlining)
            __dc_gen__object_setattr__(self, 'no_splice', no_splice)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'observed',
                'dicts',
                'watched',
                'speculates',
                'direct_entries',
                'allow_instrumented',
                'inlining',
                'no_splice',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"observed={self.observed!r}")
            if (s := __dc_gen__short_repr__(self.dicts)) is not None:
                parts.append(f"dicts={s}")
            parts.append(f"watched={self.watched!r}")
            parts.append(f"speculates={self.speculates!r}")
            parts.append(f"direct_entries={self.direct_entries!r}")
            parts.append(f"allow_instrumented={self.allow_instrumented!r}")
            if (s := __dc_gen__short_repr__(self.inlining)) is not None:
                parts.append(f"inlining={s}")
            if (s := __dc_gen__short_repr__(self.no_splice)) is not None:
                parts.append(f"no_splice={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0d8ad38cdece6a2710cad4579f58ee8ef8e732bf',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('profile', True, True, None, True, True, None, False, None), 'instance', 'factory', 'sh"
            "ort'), (('profiles', True, True, None, True, True, None, False, None), 'instance', 'value', 'or_none'), (("
            "'calls', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('spliced', Tru"
            "e, True, None, True, True, None, False, None), 'instance', 'value', False), (('despecialized', True, True,"
            " None, True, True, None, False, None), 'instance', 'value', 'short'), (('big_ints', True, True, None, True"
            ", True, None, False, None), 'instance', 'value', 'short'), (('managed_dict', True, True, None, True, True,"
            " None, False, None), 'instance', 'value', 'short'), (('recording', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', 'short')), False), ((False,), (), ('add',), (False, False), ((), (), False"
            ", False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.inputs', 'LiftFeedback'),
    ),
)
def _process_dataclass__0d8ad38cdece6a2710cad4579f58ee8ef8e732bf():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__big_ints__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__calls__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__despecialized__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__managed_dict__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__profiles__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__recording__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__spliced__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__factory__profile__ = __dc_gen__spec__.fields[0].default_factory
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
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
                    self.profile == other.profile and
                    self.profiles == other.profiles and
                    self.calls == other.calls and
                    self.spliced == other.spliced and
                    self.despecialized == other.despecialized and
                    self.big_ints == other.big_ints and
                    self.managed_dict == other.managed_dict and
                    self.recording == other.recording
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('profile', 'profiles', 'calls', 'spliced', 'despecialized', 'big_ints', 'managed_dict', 'recording'))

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
                self.profile,
                self.profiles,
                self.calls,
                self.spliced,
                self.despecialized,
                self.big_ints,
                self.managed_dict,
                self.recording,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            profile=__dc_gen__HAS_DEFAULT_FACTORY__,
            profiles=__dc_gen__init__default__profiles__,
            calls=__dc_gen__init__default__calls__,
            spliced=__dc_gen__init__default__spliced__,
            despecialized=__dc_gen__init__default__despecialized__,
            big_ints=__dc_gen__init__default__big_ints__,
            managed_dict=__dc_gen__init__default__managed_dict__,
            recording=__dc_gen__init__default__recording__,
        ):
            __dc_gen__object_setattr__(self, 'profile', __dc_gen__init__factory__profile__() if profile is __dc_gen__HAS_DEFAULT_FACTORY__ else profile)
            __dc_gen__object_setattr__(self, 'profiles', profiles)
            __dc_gen__object_setattr__(self, 'calls', calls)
            __dc_gen__object_setattr__(self, 'spliced', spliced)
            __dc_gen__object_setattr__(self, 'despecialized', despecialized)
            __dc_gen__object_setattr__(self, 'big_ints', big_ints)
            __dc_gen__object_setattr__(self, 'managed_dict', managed_dict)
            __dc_gen__object_setattr__(self, 'recording', recording)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'profile',
                'profiles',
                'calls',
                'spliced',
                'despecialized',
                'big_ints',
                'managed_dict',
                'recording',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.profile)) is not None:
                parts.append(f"profile={s}")
            if (v := self.profiles) is not None:
                parts.append(f"profiles={v!r}")
            if (s := __dc_gen__short_repr__(self.calls)) is not None:
                parts.append(f"calls={s}")
            parts.append(f"spliced={self.spliced!r}")
            if (s := __dc_gen__short_repr__(self.despecialized)) is not None:
                parts.append(f"despecialized={s}")
            if (s := __dc_gen__short_repr__(self.big_ints)) is not None:
                parts.append(f"big_ints={s}")
            if (s := __dc_gen__short_repr__(self.managed_dict)) is not None:
                parts.append(f"managed_dict={s}")
            if (s := __dc_gen__short_repr__(self.recording)) is not None:
                parts.append(f"recording={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='46ad3b9cb65f0672d6471a3a886b81f11fb0ff5d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('code', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('decoded', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('nl"
            "ocalsplus', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.inputs', 'LiftTarget'),
    ),
)
def _process_dataclass__46ad3b9cb65f0672d6471a3a886b81f11fb0ff5d():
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
                    self.code == other.code and
                    self.decoded == other.decoded and
                    self.nlocalsplus == other.nlocalsplus
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('code', 'decoded', 'nlocalsplus'))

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
                self.code,
                self.decoded,
                self.nlocalsplus,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            code,
            decoded,
            nlocalsplus,
        ):
            __dc_gen__object_setattr__(self, 'code', code)
            __dc_gen__object_setattr__(self, 'decoded', decoded)
            __dc_gen__object_setattr__(self, 'nlocalsplus', nlocalsplus)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'code',
                'decoded',
                'nlocalsplus',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"code={self.code!r}")
            if (s := __dc_gen__short_repr__(self.decoded)) is not None:
                parts.append(f"decoded={s}")
            parts.append(f"nlocalsplus={self.nlocalsplus!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='23fa04e848bf6635fe87b00d058470fad8acd4ff',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('code', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('decoded', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('p"
            "rofile', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('call_plans"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('big_ints', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('despecialized', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('managed_dict', True, True, "
            "None, True, False, None, False, None), 'instance', 'missing', 'short'), (('wide_chain_sites', True, True, "
            "None, True, False, None, False, None), 'instance', 'value', 'short'), (('inline', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', 'short'), (('ordered', True, True, None, True, False, None"
            ", False, None), 'instance', 'factory', 'short'), (('at', True, True, None, True, False, None, False, None)"
            ", 'instance', 'factory', 'short'), (('sites', True, True, None, True, False, None, False, None), 'instance"
            "', 'value', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), ("
            "False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.capabilities.scopes', 'LiftScope'),
    ),
)
def _process_dataclass__23fa04e848bf6635fe87b00d058470fad8acd4ff():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__inline__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__sites__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__wide_chain_sites__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__factory__at__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory__ordered__ = __dc_gen__spec__.fields[9].default_factory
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
                    self.decoded == other.decoded and
                    self.profile == other.profile and
                    self.call_plans == other.call_plans and
                    self.big_ints == other.big_ints and
                    self.despecialized == other.despecialized and
                    self.managed_dict == other.managed_dict and
                    self.wide_chain_sites == other.wide_chain_sites and
                    self.inline == other.inline and
                    self.ordered == other.ordered and
                    self.at == other.at and
                    self.sites == other.sites
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            code,
            decoded,
            profile,
            call_plans,
            big_ints,
            despecialized,
            managed_dict,
            wide_chain_sites=__dc_gen__init__default__wide_chain_sites__,
            inline=__dc_gen__init__default__inline__,
            ordered=__dc_gen__HAS_DEFAULT_FACTORY__,
            at=__dc_gen__HAS_DEFAULT_FACTORY__,
            sites=__dc_gen__init__default__sites__,
        ):
            self.code = code
            self.decoded = decoded
            self.profile = profile
            self.call_plans = call_plans
            self.big_ints = big_ints
            self.despecialized = despecialized
            self.managed_dict = managed_dict
            self.wide_chain_sites = wide_chain_sites
            self.inline = inline
            self.ordered = __dc_gen__init__factory__ordered__() if ordered is __dc_gen__HAS_DEFAULT_FACTORY__ else ordered
            self.at = __dc_gen__init__factory__at__() if at is __dc_gen__HAS_DEFAULT_FACTORY__ else at
            self.sites = sites

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'code',
                'decoded',
                'profile',
                'call_plans',
                'big_ints',
                'despecialized',
                'managed_dict',
                'wide_chain_sites',
                'inline',
                'ordered',
                'at',
                'sites',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"code={self.code!r}")
            if (s := __dc_gen__short_repr__(self.decoded)) is not None:
                parts.append(f"decoded={s}")
            if (s := __dc_gen__short_repr__(self.profile)) is not None:
                parts.append(f"profile={s}")
            if (s := __dc_gen__short_repr__(self.call_plans)) is not None:
                parts.append(f"call_plans={s}")
            if (s := __dc_gen__short_repr__(self.big_ints)) is not None:
                parts.append(f"big_ints={s}")
            if (s := __dc_gen__short_repr__(self.despecialized)) is not None:
                parts.append(f"despecialized={s}")
            if (s := __dc_gen__short_repr__(self.managed_dict)) is not None:
                parts.append(f"managed_dict={s}")
            if (s := __dc_gen__short_repr__(self.wide_chain_sites)) is not None:
                parts.append(f"wide_chain_sites={s}")
            if (s := __dc_gen__short_repr__(self.inline)) is not None:
                parts.append(f"inline={s}")
            if (s := __dc_gen__short_repr__(self.ordered)) is not None:
                parts.append(f"ordered={s}")
            if (s := __dc_gen__short_repr__(self.at)) is not None:
                parts.append(f"at={s}")
            if (s := __dc_gen__short_repr__(self.sites)) is not None:
                parts.append(f"sites={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='660f3fe2fed89a4124863aad84f1802e840501a0',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('block', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('state', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('"
            "ctx', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False"
            ",), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.inlining.common', 'BodyArrival'),
    ),
)
def _process_dataclass__660f3fe2fed89a4124863aad84f1802e840501a0():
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
                    self.block == other.block and
                    self.state == other.state and
                    self.ctx == other.ctx
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            block,
            state,
            ctx,
        ):
            self.block = block
            self.state = state
            self.ctx = ctx

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'block',
                'state',
                'ctx',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.block)) is not None:
                parts.append(f"block={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.ctx)) is not None:
                parts.append(f"ctx={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='48b4f1492cda16cbd425207dac7f85e4d3963d8a',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('arrivals', True, True, None, True, False, None, False, None), 'instance', 'factory',"
            " 'short'), (('stack_phis', True, True, None, True, False, None, False, None), 'instance', 'factory', 'shor"
            "t'), (('local_phis', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), ("
            "('deferred_phis', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('e"
            "ntry_locals', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('opene"
            "d', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ()"
            ", ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.inlining.common', 'BodyJoin'),
    ),
)
def _process_dataclass__48b4f1492cda16cbd425207dac7f85e4d3963d8a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__opened__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__factory__arrivals__ = __dc_gen__spec__.fields[0].default_factory
        __dc_gen__init__factory__deferred_phis__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__entry_locals__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__init__factory__local_phis__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__init__factory__stack_phis__ = __dc_gen__spec__.fields[1].default_factory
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
                    self.arrivals == other.arrivals and
                    self.stack_phis == other.stack_phis and
                    self.local_phis == other.local_phis and
                    self.deferred_phis == other.deferred_phis and
                    self.entry_locals == other.entry_locals and
                    self.opened == other.opened
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            arrivals=__dc_gen__HAS_DEFAULT_FACTORY__,
            stack_phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            local_phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            deferred_phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            entry_locals=__dc_gen__HAS_DEFAULT_FACTORY__,
            opened=__dc_gen__init__default__opened__,
        ):
            self.arrivals = __dc_gen__init__factory__arrivals__() if arrivals is __dc_gen__HAS_DEFAULT_FACTORY__ else arrivals
            self.stack_phis = __dc_gen__init__factory__stack_phis__() if stack_phis is __dc_gen__HAS_DEFAULT_FACTORY__ else stack_phis
            self.local_phis = __dc_gen__init__factory__local_phis__() if local_phis is __dc_gen__HAS_DEFAULT_FACTORY__ else local_phis
            self.deferred_phis = __dc_gen__init__factory__deferred_phis__() if deferred_phis is __dc_gen__HAS_DEFAULT_FACTORY__ else deferred_phis
            self.entry_locals = __dc_gen__init__factory__entry_locals__() if entry_locals is __dc_gen__HAS_DEFAULT_FACTORY__ else entry_locals
            self.opened = opened

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'arrivals',
                'stack_phis',
                'local_phis',
                'deferred_phis',
                'entry_locals',
                'opened',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.arrivals)) is not None:
                parts.append(f"arrivals={s}")
            if (s := __dc_gen__short_repr__(self.stack_phis)) is not None:
                parts.append(f"stack_phis={s}")
            if (s := __dc_gen__short_repr__(self.local_phis)) is not None:
                parts.append(f"local_phis={s}")
            if (s := __dc_gen__short_repr__(self.deferred_phis)) is not None:
                parts.append(f"deferred_phis={s}")
            if (s := __dc_gen__short_repr__(self.entry_locals)) is not None:
                parts.append(f"entry_locals={s}")
            parts.append(f"opened={self.opened!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d79a906af5348413602ec2a5e642a37630f3dad0',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('argcount', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('kwonly', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "npos', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kw_slots', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('varkw_pairs', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('pos_defaults', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', 'short'), (('kw_defaults', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ('set_none',), (Fal"
            "se, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.inlining.common', 'BoundParams'),
    ),
)
def _process_dataclass__d79a906af5348413602ec2a5e642a37630f3dad0():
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
                    self.argcount == other.argcount and
                    self.kwonly == other.kwonly and
                    self.npos == other.npos and
                    self.kw_slots == other.kw_slots and
                    self.varkw_pairs == other.varkw_pairs and
                    self.pos_defaults == other.pos_defaults and
                    self.kw_defaults == other.kw_defaults
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            argcount,
            kwonly,
            npos,
            kw_slots,
            varkw_pairs,
            pos_defaults,
            kw_defaults,
        ):
            self.argcount = argcount
            self.kwonly = kwonly
            self.npos = npos
            self.kw_slots = kw_slots
            self.varkw_pairs = varkw_pairs
            self.pos_defaults = pos_defaults
            self.kw_defaults = kw_defaults

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'argcount',
                'kwonly',
                'npos',
                'kw_slots',
                'varkw_pairs',
                'pos_defaults',
                'kw_defaults',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"argcount={self.argcount!r}")
            parts.append(f"kwonly={self.kwonly!r}")
            parts.append(f"npos={self.npos!r}")
            parts.append(f"kw_slots={self.kw_slots!r}")
            parts.append(f"varkw_pairs={self.varkw_pairs!r}")
            if (s := __dc_gen__short_repr__(self.pos_defaults)) is not None:
                parts.append(f"pos_defaults={s}")
            if (s := __dc_gen__short_repr__(self.kw_defaults)) is not None:
                parts.append(f"kw_defaults={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='df678de0202c5e2356e8e73119523348a1b4e95a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('block', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('state', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('held'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('result', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False)), 'short'), ((False,), (), ('add',)"
            ", (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.inlining.common', 'Exit'),
    ),
)
def _process_dataclass__df678de0202c5e2356e8e73119523348a1b4e95a():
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
                    self.block == other.block and
                    self.state == other.state and
                    self.held == other.held and
                    self.result == other.result
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('block', 'state', 'held', 'result'))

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
                self.block,
                self.state,
                self.held,
                self.result,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            block,
            state,
            held,
            result,
        ):
            __dc_gen__object_setattr__(self, 'block', block)
            __dc_gen__object_setattr__(self, 'state', state)
            __dc_gen__object_setattr__(self, 'held', held)
            __dc_gen__object_setattr__(self, 'result', result)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'block',
                'state',
                'held',
                'result',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.block)) is not None:
                parts.append(f"block={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.held)) is not None:
                parts.append(f"held={s}")
            if (s := __dc_gen__short_repr__(self.result)) is not None:
                parts.append(f"result={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='21c632dec05f98983006282e0b3264b531480a42',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('mark', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('base_state', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'),"
            " (('base_inline', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('s"
            "aved_null_done', True, True, None, True, False, None, False, None), 'instance', 'missing', 'or_none'), (('"
            "saved_taken', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('saved"
            "_spliced', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('saved_he"
            "ld_back', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fal"
            "se,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.inlining.common', 'SplitSnapshot'),
    ),
)
def _process_dataclass__21c632dec05f98983006282e0b3264b531480a42():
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
                    self.mark == other.mark and
                    self.base_state == other.base_state and
                    self.base_inline == other.base_inline and
                    self.saved_null_done == other.saved_null_done and
                    self.saved_taken == other.saved_taken and
                    self.saved_spliced == other.saved_spliced and
                    self.saved_held_back == other.saved_held_back
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            mark,
            base_state,
            base_inline,
            saved_null_done,
            saved_taken,
            saved_spliced,
            saved_held_back,
        ):
            self.mark = mark
            self.base_state = base_state
            self.base_inline = base_inline
            self.saved_null_done = saved_null_done
            self.saved_taken = saved_taken
            self.saved_spliced = saved_spliced
            self.saved_held_back = saved_held_back

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'mark',
                'base_state',
                'base_inline',
                'saved_null_done',
                'saved_taken',
                'saved_spliced',
                'saved_held_back',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.mark)) is not None:
                parts.append(f"mark={s}")
            if (s := __dc_gen__short_repr__(self.base_state)) is not None:
                parts.append(f"base_state={s}")
            if (s := __dc_gen__short_repr__(self.base_inline)) is not None:
                parts.append(f"base_inline={s}")
            if (v := self.saved_null_done) is not None:
                parts.append(f"saved_null_done={v!r}")
            if (s := __dc_gen__short_repr__(self.saved_taken)) is not None:
                parts.append(f"saved_taken={s}")
            if (s := __dc_gen__short_repr__(self.saved_spliced)) is not None:
                parts.append(f"saved_spliced={s}")
            parts.append(f"saved_held_back={self.saved_held_back!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e9d1f48c8cb6554fae29e323766a26d14e85df9c',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('decoded', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "'short'), (('for_lbl', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('body_lbl', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('body_ord"
            "er', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('stages', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('set"
            "_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.inlining.genexpr.planning', 'GenexprPlan'),
    ),
)
def _process_dataclass__e9d1f48c8cb6554fae29e323766a26d14e85df9c():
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
                    self.decoded == other.decoded and
                    self.for_lbl == other.for_lbl and
                    self.body_lbl == other.body_lbl and
                    self.body_order == other.body_order and
                    self.stages == other.stages
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            decoded,
            for_lbl,
            body_lbl,
            body_order,
            stages,
        ):
            self.decoded = decoded
            self.for_lbl = for_lbl
            self.body_lbl = body_lbl
            self.body_order = body_order
            self.stages = stages

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'decoded',
                'for_lbl',
                'body_lbl',
                'body_order',
                'stages',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.decoded)) is not None:
                parts.append(f"decoded={s}")
            parts.append(f"for_lbl={self.for_lbl!r}")
            parts.append(f"body_lbl={self.body_lbl!r}")
            if (s := __dc_gen__short_repr__(self.body_order)) is not None:
                parts.append(f"body_order={s}")
            parts.append(f"stages={self.stages!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='268321352c170400c1b8e0c1c94ef9de3036886e',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('src_val', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('seq"
            "_cls', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('need_guard_ver',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False), (('elems', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'value', False), (('dict_mode', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'value', False), (('dict_frozen', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'value', False), (('zip_stages', True, True, None, True, False, None, False, "
            "None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False,"
            " False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.inlining.genexpr.planning', 'StageSpec'),
    ),
)
def _process_dataclass__268321352c170400c1b8e0c1c94ef9de3036886e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__dict_frozen__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__dict_mode__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__elems__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__need_guard_ver__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__seq_cls__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__zip_stages__ = __dc_gen__spec__.fields[7].default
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
                    self.src_val == other.src_val and
                    self.seq_cls == other.seq_cls and
                    self.need_guard_ver == other.need_guard_ver and
                    self.elems == other.elems and
                    self.dict_mode == other.dict_mode and
                    self.dict_frozen == other.dict_frozen and
                    self.zip_stages == other.zip_stages
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            kind,
            src_val,
            seq_cls=__dc_gen__init__default__seq_cls__,
            need_guard_ver=__dc_gen__init__default__need_guard_ver__,
            elems=__dc_gen__init__default__elems__,
            dict_mode=__dc_gen__init__default__dict_mode__,
            dict_frozen=__dc_gen__init__default__dict_frozen__,
            zip_stages=__dc_gen__init__default__zip_stages__,
        ):
            self.kind = kind
            self.src_val = src_val
            self.seq_cls = seq_cls
            self.need_guard_ver = need_guard_ver
            self.elems = elems
            self.dict_mode = dict_mode
            self.dict_frozen = dict_frozen
            self.zip_stages = zip_stages

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
                'src_val',
                'seq_cls',
                'need_guard_ver',
                'elems',
                'dict_mode',
                'dict_frozen',
                'zip_stages',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}, "
                f"src_val={self.src_val!r}, "
                f"seq_cls={self.seq_cls!r}, "
                f"need_guard_ver={self.need_guard_ver!r}, "
                f"elems={self.elems!r}, "
                f"dict_mode={self.dict_mode!r}, "
                f"dict_frozen={self.dict_frozen!r}, "
                f"zip_stages={self.zip_stages!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='78959af62bd318289570a4a585d1f6a97b14e7a2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cond', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('ways', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('given"
            "_up', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('close_on_hot'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('cold_way', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', 'or_none'), (('pre_state', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ('add',),"
            " (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.inlining.splicecfg', '_BranchCond'),
    ),
)
def _process_dataclass__78959af62bd318289570a4a585d1f6a97b14e7a2():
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
                    self.cond == other.cond and
                    self.ways == other.ways and
                    self.given_up == other.given_up and
                    self.close_on_hot == other.close_on_hot and
                    self.cold_way == other.cold_way and
                    self.pre_state == other.pre_state
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cond', 'ways', 'given_up', 'close_on_hot', 'cold_way', 'pre_state'))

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
                self.cond,
                self.ways,
                self.given_up,
                self.close_on_hot,
                self.cold_way,
                self.pre_state,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cond,
            ways,
            given_up,
            close_on_hot,
            cold_way,
            pre_state,
        ):
            __dc_gen__object_setattr__(self, 'cond', cond)
            __dc_gen__object_setattr__(self, 'ways', ways)
            __dc_gen__object_setattr__(self, 'given_up', given_up)
            __dc_gen__object_setattr__(self, 'close_on_hot', close_on_hot)
            __dc_gen__object_setattr__(self, 'cold_way', cold_way)
            __dc_gen__object_setattr__(self, 'pre_state', pre_state)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cond',
                'ways',
                'given_up',
                'close_on_hot',
                'cold_way',
                'pre_state',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.cond)) is not None:
                parts.append(f"cond={s}")
            parts.append(f"ways={self.ways!r}")
            if (s := __dc_gen__short_repr__(self.given_up)) is not None:
                parts.append(f"given_up={s}")
            if (s := __dc_gen__short_repr__(self.close_on_hot)) is not None:
                parts.append(f"close_on_hot={s}")
            if (v := self.cold_way) is not None:
                parts.append(f"cold_way={v!r}")
            if (s := __dc_gen__short_repr__(self.pre_state)) is not None:
                parts.append(f"pre_state={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fa26aab88dabfbaa67ffe214b1578dbf9c1c442d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('instr', True, True, None, True, True, None, False, None), 'instance', 'missing', 'shor"
            "t'), (('func', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('nparams"
            "', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('window', True, True"
            ", None, True, True, None, False, None), 'instance', 'missing', False), (('kwnames', True, True, None, True"
            ", True, None, False, None), 'instance', 'value', 'short'), (('explicit_args', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', 'short'), (('bound_self', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'value', 'short'), (('bound_self_val', True, True, None, True, True, None, False,"
            " None), 'instance', 'value', 'short'), (('ctor_inst', True, True, None, True, True, None, False, None), 'i"
            "nstance', 'value', 'short'), (('extra_drop', True, True, None, True, True, None, False, None), 'instance',"
            " 'value', 'short'), (('swap_pair', True, True, None, True, True, None, False, None), 'instance', 'value', "
            "False), (('rotate_setitem', True, True, None, True, True, None, False, None), 'instance', 'value', False),"
            " (('discard_result', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('gua"
            "rd_self', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('guard_other'"
            ", True, True, None, True, True, None, False, None), 'instance', 'value', 'or_none'), (('guard_prop', True,"
            " True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('guard_is', True, True, None"
            ", True, True, None, False, None), 'instance', 'value', 'short'), (('forbid_not_implemented', True, True, N"
            "one, True, True, None, False, None), 'instance', 'value', False), (('require_nonneg_int', True, True, None"
            ", True, True, None, False, None), 'instance', 'value', False), (('varargs_tuple', True, True, None, True, "
            "True, None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('add',), (False, False),"
            " ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.inlining.splicing', 'SpliceRequest'),
    ),
)
def _process_dataclass__fa26aab88dabfbaa67ffe214b1578dbf9c1c442d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__bound_self__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__bound_self_val__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__ctor_inst__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__discard_result__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__explicit_args__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__extra_drop__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__forbid_not_implemented__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__guard_is__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__guard_other__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__guard_prop__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__guard_self__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__kwnames__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__require_nonneg_int__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__rotate_setitem__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__swap_pair__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__varargs_tuple__ = __dc_gen__spec__.fields[19].default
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
                    self.func == other.func and
                    self.nparams == other.nparams and
                    self.window == other.window and
                    self.kwnames == other.kwnames and
                    self.explicit_args == other.explicit_args and
                    self.bound_self == other.bound_self and
                    self.bound_self_val == other.bound_self_val and
                    self.ctor_inst == other.ctor_inst and
                    self.extra_drop == other.extra_drop and
                    self.swap_pair == other.swap_pair and
                    self.rotate_setitem == other.rotate_setitem and
                    self.discard_result == other.discard_result and
                    self.guard_self == other.guard_self and
                    self.guard_other == other.guard_other and
                    self.guard_prop == other.guard_prop and
                    self.guard_is == other.guard_is and
                    self.forbid_not_implemented == other.forbid_not_implemented and
                    self.require_nonneg_int == other.require_nonneg_int and
                    self.varargs_tuple == other.varargs_tuple
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('instr', 'func', 'nparams', 'window', 'kwnames', 'explicit_args', 'bound_self', 'bound_self_val', 'ctor_inst', 'extra_drop', 'swap_pair', 'rotate_setitem', 'discard_result', 'guard_self', 'guard_other', 'guard_prop', 'guard_is', 'forbid_not_implemented', 'require_nonneg_int', 'varargs_tuple'))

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
                self.func,
                self.nparams,
                self.window,
                self.kwnames,
                self.explicit_args,
                self.bound_self,
                self.bound_self_val,
                self.ctor_inst,
                self.extra_drop,
                self.swap_pair,
                self.rotate_setitem,
                self.discard_result,
                self.guard_self,
                self.guard_other,
                self.guard_prop,
                self.guard_is,
                self.forbid_not_implemented,
                self.require_nonneg_int,
                self.varargs_tuple,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            instr,
            func,
            nparams,
            window,
            kwnames=__dc_gen__init__default__kwnames__,
            explicit_args=__dc_gen__init__default__explicit_args__,
            bound_self=__dc_gen__init__default__bound_self__,
            bound_self_val=__dc_gen__init__default__bound_self_val__,
            ctor_inst=__dc_gen__init__default__ctor_inst__,
            extra_drop=__dc_gen__init__default__extra_drop__,
            swap_pair=__dc_gen__init__default__swap_pair__,
            rotate_setitem=__dc_gen__init__default__rotate_setitem__,
            discard_result=__dc_gen__init__default__discard_result__,
            guard_self=__dc_gen__init__default__guard_self__,
            guard_other=__dc_gen__init__default__guard_other__,
            guard_prop=__dc_gen__init__default__guard_prop__,
            guard_is=__dc_gen__init__default__guard_is__,
            forbid_not_implemented=__dc_gen__init__default__forbid_not_implemented__,
            require_nonneg_int=__dc_gen__init__default__require_nonneg_int__,
            varargs_tuple=__dc_gen__init__default__varargs_tuple__,
        ):
            __dc_gen__object_setattr__(self, 'instr', instr)
            __dc_gen__object_setattr__(self, 'func', func)
            __dc_gen__object_setattr__(self, 'nparams', nparams)
            __dc_gen__object_setattr__(self, 'window', window)
            __dc_gen__object_setattr__(self, 'kwnames', kwnames)
            __dc_gen__object_setattr__(self, 'explicit_args', explicit_args)
            __dc_gen__object_setattr__(self, 'bound_self', bound_self)
            __dc_gen__object_setattr__(self, 'bound_self_val', bound_self_val)
            __dc_gen__object_setattr__(self, 'ctor_inst', ctor_inst)
            __dc_gen__object_setattr__(self, 'extra_drop', extra_drop)
            __dc_gen__object_setattr__(self, 'swap_pair', swap_pair)
            __dc_gen__object_setattr__(self, 'rotate_setitem', rotate_setitem)
            __dc_gen__object_setattr__(self, 'discard_result', discard_result)
            __dc_gen__object_setattr__(self, 'guard_self', guard_self)
            __dc_gen__object_setattr__(self, 'guard_other', guard_other)
            __dc_gen__object_setattr__(self, 'guard_prop', guard_prop)
            __dc_gen__object_setattr__(self, 'guard_is', guard_is)
            __dc_gen__object_setattr__(self, 'forbid_not_implemented', forbid_not_implemented)
            __dc_gen__object_setattr__(self, 'require_nonneg_int', require_nonneg_int)
            __dc_gen__object_setattr__(self, 'varargs_tuple', varargs_tuple)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'instr',
                'func',
                'nparams',
                'window',
                'kwnames',
                'explicit_args',
                'bound_self',
                'bound_self_val',
                'ctor_inst',
                'extra_drop',
                'swap_pair',
                'rotate_setitem',
                'discard_result',
                'guard_self',
                'guard_other',
                'guard_prop',
                'guard_is',
                'forbid_not_implemented',
                'require_nonneg_int',
                'varargs_tuple',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"func={self.func!r}")
            parts.append(f"nparams={self.nparams!r}")
            parts.append(f"window={self.window!r}")
            if (s := __dc_gen__short_repr__(self.kwnames)) is not None:
                parts.append(f"kwnames={s}")
            if (s := __dc_gen__short_repr__(self.explicit_args)) is not None:
                parts.append(f"explicit_args={s}")
            if (s := __dc_gen__short_repr__(self.bound_self)) is not None:
                parts.append(f"bound_self={s}")
            if (s := __dc_gen__short_repr__(self.bound_self_val)) is not None:
                parts.append(f"bound_self_val={s}")
            if (s := __dc_gen__short_repr__(self.ctor_inst)) is not None:
                parts.append(f"ctor_inst={s}")
            if (s := __dc_gen__short_repr__(self.extra_drop)) is not None:
                parts.append(f"extra_drop={s}")
            parts.append(f"swap_pair={self.swap_pair!r}")
            parts.append(f"rotate_setitem={self.rotate_setitem!r}")
            parts.append(f"discard_result={self.discard_result!r}")
            if (s := __dc_gen__short_repr__(self.guard_self)) is not None:
                parts.append(f"guard_self={s}")
            if (v := self.guard_other) is not None:
                parts.append(f"guard_other={v!r}")
            if (s := __dc_gen__short_repr__(self.guard_prop)) is not None:
                parts.append(f"guard_prop={s}")
            if (s := __dc_gen__short_repr__(self.guard_is)) is not None:
                parts.append(f"guard_is={s}")
            parts.append(f"forbid_not_implemented={self.forbid_not_implemented!r}")
            parts.append(f"require_nonneg_int={self.require_nonneg_int!r}")
            if (s := __dc_gen__short_repr__(self.varargs_tuple)) is not None:
                parts.append(f"varargs_tuple={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='939359aede66750cb55af39b98449c73a02cd37d',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('code', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('depth', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('versi"
            "on', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('loop_depth', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('cond_depth', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('await_end', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', 'short'), (('is_await_coro', True, True, None, True,"
            " False, None, False, None), 'instance', 'missing', False), (('virtual_arg_roots', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', 'short'), (('has_varargs', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', False), (('has_varkw', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'missing', False), (('bound', True, True, None, True, False, None, False, None), "
            "'instance', 'missing', 'short'), (('decoded', True, True, None, True, False, None, False, None), 'instance"
            "', 'missing', 'short'), (('order', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', 'short'), (('live_instrs', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.inlining.splicing', '_SplicePlan'),
    ),
)
def _process_dataclass__939359aede66750cb55af39b98449c73a02cd37d():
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
                    self.code == other.code and
                    self.depth == other.depth and
                    self.version == other.version and
                    self.loop_depth == other.loop_depth and
                    self.cond_depth == other.cond_depth and
                    self.await_end == other.await_end and
                    self.is_await_coro == other.is_await_coro and
                    self.virtual_arg_roots == other.virtual_arg_roots and
                    self.has_varargs == other.has_varargs and
                    self.has_varkw == other.has_varkw and
                    self.bound == other.bound and
                    self.decoded == other.decoded and
                    self.order == other.order and
                    self.live_instrs == other.live_instrs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            code,
            depth,
            version,
            loop_depth,
            cond_depth,
            await_end,
            is_await_coro,
            virtual_arg_roots,
            has_varargs,
            has_varkw,
            bound,
            decoded,
            order,
            live_instrs,
        ):
            self.code = code
            self.depth = depth
            self.version = version
            self.loop_depth = loop_depth
            self.cond_depth = cond_depth
            self.await_end = await_end
            self.is_await_coro = is_await_coro
            self.virtual_arg_roots = virtual_arg_roots
            self.has_varargs = has_varargs
            self.has_varkw = has_varkw
            self.bound = bound
            self.decoded = decoded
            self.order = order
            self.live_instrs = live_instrs

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'code',
                'depth',
                'version',
                'loop_depth',
                'cond_depth',
                'await_end',
                'is_await_coro',
                'virtual_arg_roots',
                'has_varargs',
                'has_varkw',
                'bound',
                'decoded',
                'order',
                'live_instrs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"code={self.code!r}")
            parts.append(f"depth={self.depth!r}")
            parts.append(f"version={self.version!r}")
            parts.append(f"loop_depth={self.loop_depth!r}")
            parts.append(f"cond_depth={self.cond_depth!r}")
            if (s := __dc_gen__short_repr__(self.await_end)) is not None:
                parts.append(f"await_end={s}")
            parts.append(f"is_await_coro={self.is_await_coro!r}")
            if (s := __dc_gen__short_repr__(self.virtual_arg_roots)) is not None:
                parts.append(f"virtual_arg_roots={s}")
            parts.append(f"has_varargs={self.has_varargs!r}")
            parts.append(f"has_varkw={self.has_varkw!r}")
            if (s := __dc_gen__short_repr__(self.bound)) is not None:
                parts.append(f"bound={s}")
            if (s := __dc_gen__short_repr__(self.decoded)) is not None:
                parts.append(f"decoded={s}")
            if (s := __dc_gen__short_repr__(self.order)) is not None:
                parts.append(f"order={s}")
            parts.append(f"live_instrs={self.live_instrs!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0c501b0f395117a1002d359fd365c5e3bbdd5fb3',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('vals', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('bound', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('rep"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('droppable', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('stored', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False), (('predicted', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'missing', False), (('lives', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'missing', 'short'), (('flagged', True, True, None, True, False, None, False, None)"
            ", 'instance', 'missing', False), (('same_local', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', False), (('same_pending_val', True, True, None, True, False, None, False, None), 'instanc"
            "e', 'missing', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), ()"
            ", (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.lifter.joins', '_LocalJoinInfo'),
    ),
)
def _process_dataclass__0c501b0f395117a1002d359fd365c5e3bbdd5fb3():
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
                    self.vals == other.vals and
                    self.bound == other.bound and
                    self.rep == other.rep and
                    self.droppable == other.droppable and
                    self.stored == other.stored and
                    self.predicted == other.predicted and
                    self.lives == other.lives and
                    self.flagged == other.flagged and
                    self.same_local == other.same_local and
                    self.same_pending_val == other.same_pending_val
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            vals,
            bound,
            rep,
            droppable,
            stored,
            predicted,
            lives,
            flagged,
            same_local,
            same_pending_val,
        ):
            self.vals = vals
            self.bound = bound
            self.rep = rep
            self.droppable = droppable
            self.stored = stored
            self.predicted = predicted
            self.lives = lives
            self.flagged = flagged
            self.same_local = same_local
            self.same_pending_val = same_pending_val

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'vals',
                'bound',
                'rep',
                'droppable',
                'stored',
                'predicted',
                'lives',
                'flagged',
                'same_local',
                'same_pending_val',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.vals)) is not None:
                parts.append(f"vals={s}")
            parts.append(f"bound={self.bound!r}")
            parts.append(f"rep={self.rep!r}")
            parts.append(f"droppable={self.droppable!r}")
            parts.append(f"stored={self.stored!r}")
            parts.append(f"predicted={self.predicted!r}")
            if (s := __dc_gen__short_repr__(self.lives)) is not None:
                parts.append(f"lives={s}")
            parts.append(f"flagged={self.flagged!r}")
            parts.append(f"same_local={self.same_local!r}")
            if (s := __dc_gen__short_repr__(self.same_pending_val)) is not None:
                parts.append(f"same_pending_val={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='171b0018eab249e56121bb29c827a23c17448940',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('known', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('c', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('builtin',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('dunder', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', False), (('records', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False)), 'short'), ((False,), (), ('add',), (False, False)"
            ", ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.plans', 'CallPlans'),
    ),
)
def _process_dataclass__171b0018eab249e56121bb29c827a23c17448940():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__dunder__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__records__ = __dc_gen__spec__.fields[4].default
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
                    self.known == other.known and
                    self.c == other.c and
                    self.builtin == other.builtin and
                    self.dunder == other.dunder and
                    self.records == other.records
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('known', 'c', 'builtin', 'dunder', 'records'))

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
                self.known,
                self.c,
                self.builtin,
                self.dunder,
                self.records,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            known,
            c,
            builtin,
            dunder=__dc_gen__init__default__dunder__,
            records=__dc_gen__init__default__records__,
        ):
            __dc_gen__object_setattr__(self, 'known', known)
            __dc_gen__object_setattr__(self, 'c', c)
            __dc_gen__object_setattr__(self, 'builtin', builtin)
            __dc_gen__object_setattr__(self, 'dunder', dunder)
            __dc_gen__object_setattr__(self, 'records', records)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'known',
                'c',
                'builtin',
                'dunder',
                'records',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.known)) is not None:
                parts.append(f"known={s}")
            if (s := __dc_gen__short_repr__(self.c)) is not None:
                parts.append(f"c={s}")
            if (s := __dc_gen__short_repr__(self.builtin)) is not None:
                parts.append(f"builtin={s}")
            if (s := __dc_gen__short_repr__(self.dunder)) is not None:
                parts.append(f"dunder={s}")
            if (s := __dc_gen__short_repr__(self.records)) is not None:
                parts.append(f"records={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c11fc98689cf3f28e8717a33ba34432808caa5a5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('calls', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('watch_dicts', True, True, None, True, False, None, False, None), 'instance', 'missing', 'or_none"
            "'), (('keepalive', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), Fa"
            "lse), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.plans', 'SitePlans'),
    ),
)
def _process_dataclass__c11fc98689cf3f28e8717a33ba34432808caa5a5():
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
                    self.calls == other.calls and
                    self.watch_dicts == other.watch_dicts and
                    self.keepalive == other.keepalive
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('calls', 'watch_dicts', 'keepalive'))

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
                self.calls,
                self.watch_dicts,
                self.keepalive,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            calls,
            watch_dicts,
            keepalive,
        ):
            __dc_gen__object_setattr__(self, 'calls', calls)
            __dc_gen__object_setattr__(self, 'watch_dicts', watch_dicts)
            __dc_gen__object_setattr__(self, 'keepalive', keepalive)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'calls',
                'watch_dicts',
                'keepalive',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.calls)) is not None:
                parts.append(f"calls={s}")
            if (v := self.watch_dicts) is not None:
                parts.append(f"watch_dicts={v!r}")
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
    installer_sha1='b4969176532b34203ad9e1aa27afe1de1a35577a',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('owned', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('loca"
            "l', True, True, None, True, False, None, False, None), 'instance', 'value', 'or_none')), False), ((False,)"
            ", (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.tracking', 'Entry'),
    ),
)
def _process_dataclass__b4969176532b34203ad9e1aa27afe1de1a35577a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__local__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__owned__ = __dc_gen__spec__.fields[1].default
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
                    self.local == other.local
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            value,
            owned=__dc_gen__init__default__owned__,
            local=__dc_gen__init__default__local__,
        ):
            self.value = value
            self.owned = owned
            self.local = local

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
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='103c443151bb56d7e83ad2d95736dec7df3d8ba0',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('call_state', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', 'short'), (('nparams', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('depth', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('func', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('local_cells', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'value', 'short'), (('owned_locals', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'factory', 'short'), (('maybe_unbound', True, True, None,"
            " True, False, None, False, None), 'instance', 'factory', 'short'), (('deferred', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'factory', 'short'), (('in_loop', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'value', False), (('resumed', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', 'short'), (('done', True, True, None, True, False, None, False, None), 'instance'"
            ", 'value', False), (('ran_python', True, True, None, True, False, None, False, None), 'instance', 'value',"
            " False), (('callouts', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('"
            "loop_callouts', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('monomor"
            "phized', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('window', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('quiet', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False), (('counting', True, True, None, True, False, N"
            "one, False, None), 'instance', 'value', False), (('parent_frame', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'value', 'short'), (('ctor_inst', True, True, None, True, False, None, False, None)"
            ", 'instance', 'value', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), False, Fa"
            "lse), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.tracking', 'Inline'),
    ),
)
def _process_dataclass__103c443151bb56d7e83ad2d95736dec7df3d8ba0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__callouts__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__counting__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__ctor_inst__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__done__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__in_loop__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__local_cells__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__loop_callouts__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__monomorphized__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__parent_frame__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__quiet__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__ran_python__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__resumed__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__window__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__factory__deferred__ = __dc_gen__spec__.fields[7].default_factory
        __dc_gen__init__factory__maybe_unbound__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__owned_locals__ = __dc_gen__spec__.fields[5].default_factory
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
                    self.call_state == other.call_state and
                    self.nparams == other.nparams and
                    self.depth == other.depth and
                    self.func == other.func and
                    self.local_cells == other.local_cells and
                    self.owned_locals == other.owned_locals and
                    self.maybe_unbound == other.maybe_unbound and
                    self.deferred == other.deferred and
                    self.in_loop == other.in_loop and
                    self.resumed == other.resumed and
                    self.done == other.done and
                    self.ran_python == other.ran_python and
                    self.callouts == other.callouts and
                    self.loop_callouts == other.loop_callouts and
                    self.monomorphized == other.monomorphized and
                    self.window == other.window and
                    self.quiet == other.quiet and
                    self.counting == other.counting and
                    self.parent_frame == other.parent_frame and
                    self.ctor_inst == other.ctor_inst
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            call_state,
            nparams,
            depth,
            func,
            local_cells=__dc_gen__init__default__local_cells__,
            owned_locals=__dc_gen__HAS_DEFAULT_FACTORY__,
            maybe_unbound=__dc_gen__HAS_DEFAULT_FACTORY__,
            deferred=__dc_gen__HAS_DEFAULT_FACTORY__,
            in_loop=__dc_gen__init__default__in_loop__,
            resumed=__dc_gen__init__default__resumed__,
            done=__dc_gen__init__default__done__,
            ran_python=__dc_gen__init__default__ran_python__,
            callouts=__dc_gen__init__default__callouts__,
            loop_callouts=__dc_gen__init__default__loop_callouts__,
            monomorphized=__dc_gen__init__default__monomorphized__,
            window=__dc_gen__init__default__window__,
            quiet=__dc_gen__init__default__quiet__,
            counting=__dc_gen__init__default__counting__,
            parent_frame=__dc_gen__init__default__parent_frame__,
            ctor_inst=__dc_gen__init__default__ctor_inst__,
        ):
            self.call_state = call_state
            self.nparams = nparams
            self.depth = depth
            self.func = func
            self.local_cells = local_cells
            self.owned_locals = __dc_gen__init__factory__owned_locals__() if owned_locals is __dc_gen__HAS_DEFAULT_FACTORY__ else owned_locals
            self.maybe_unbound = __dc_gen__init__factory__maybe_unbound__() if maybe_unbound is __dc_gen__HAS_DEFAULT_FACTORY__ else maybe_unbound
            self.deferred = __dc_gen__init__factory__deferred__() if deferred is __dc_gen__HAS_DEFAULT_FACTORY__ else deferred
            self.in_loop = in_loop
            self.resumed = resumed
            self.done = done
            self.ran_python = ran_python
            self.callouts = callouts
            self.loop_callouts = loop_callouts
            self.monomorphized = monomorphized
            self.window = window
            self.quiet = quiet
            self.counting = counting
            self.parent_frame = parent_frame
            self.ctor_inst = ctor_inst

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'call_state',
                'nparams',
                'depth',
                'func',
                'local_cells',
                'owned_locals',
                'maybe_unbound',
                'deferred',
                'in_loop',
                'resumed',
                'done',
                'ran_python',
                'callouts',
                'loop_callouts',
                'monomorphized',
                'window',
                'quiet',
                'counting',
                'parent_frame',
                'ctor_inst',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.call_state)) is not None:
                parts.append(f"call_state={s}")
            parts.append(f"nparams={self.nparams!r}")
            parts.append(f"depth={self.depth!r}")
            parts.append(f"func={self.func!r}")
            if (s := __dc_gen__short_repr__(self.local_cells)) is not None:
                parts.append(f"local_cells={s}")
            if (s := __dc_gen__short_repr__(self.owned_locals)) is not None:
                parts.append(f"owned_locals={s}")
            if (s := __dc_gen__short_repr__(self.maybe_unbound)) is not None:
                parts.append(f"maybe_unbound={s}")
            if (s := __dc_gen__short_repr__(self.deferred)) is not None:
                parts.append(f"deferred={s}")
            parts.append(f"in_loop={self.in_loop!r}")
            if (s := __dc_gen__short_repr__(self.resumed)) is not None:
                parts.append(f"resumed={s}")
            parts.append(f"done={self.done!r}")
            parts.append(f"ran_python={self.ran_python!r}")
            parts.append(f"callouts={self.callouts!r}")
            parts.append(f"loop_callouts={self.loop_callouts!r}")
            parts.append(f"monomorphized={self.monomorphized!r}")
            parts.append(f"window={self.window!r}")
            parts.append(f"quiet={self.quiet!r}")
            parts.append(f"counting={self.counting!r}")
            if (s := __dc_gen__short_repr__(self.parent_frame)) is not None:
                parts.append(f"parent_frame={s}")
            if (s := __dc_gen__short_repr__(self.ctor_inst)) is not None:
                parts.append(f"ctor_inst={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7adda2f7bbd3271cc526fadfd6ba0a5badd9c0b1',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('stack', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('locals', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (("
            "'ints', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('floats', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('types', True, True, N"
            "one, True, False, None, False, None), 'instance', 'factory', 'short'), (('live', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'factory', 'short'), (('poly_types', True, True, None, True, False, "
            "None, False, None), 'instance', 'factory', 'short'), (('needs_frame_guard_mask', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, Fals"
            "e), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lifting.tracking', 'State'),
    ),
)
def _process_dataclass__7adda2f7bbd3271cc526fadfd6ba0a5badd9c0b1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__needs_frame_guard_mask__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__factory__live__ = __dc_gen__spec__.fields[5].default_factory
        __dc_gen__init__factory__poly_types__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__types__ = __dc_gen__spec__.fields[4].default_factory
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
                    self.stack == other.stack and
                    self.locals == other.locals and
                    self.ints == other.ints and
                    self.floats == other.floats and
                    self.types == other.types and
                    self.live == other.live and
                    self.poly_types == other.poly_types and
                    self.needs_frame_guard_mask == other.needs_frame_guard_mask
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            stack,
            locals,
            ints,
            floats,
            types=__dc_gen__HAS_DEFAULT_FACTORY__,
            live=__dc_gen__HAS_DEFAULT_FACTORY__,
            poly_types=__dc_gen__HAS_DEFAULT_FACTORY__,
            needs_frame_guard_mask=__dc_gen__init__default__needs_frame_guard_mask__,
        ):
            self.stack = stack
            self.locals = locals
            self.ints = ints
            self.floats = floats
            self.types = __dc_gen__init__factory__types__() if types is __dc_gen__HAS_DEFAULT_FACTORY__ else types
            self.live = __dc_gen__init__factory__live__() if live is __dc_gen__HAS_DEFAULT_FACTORY__ else live
            self.poly_types = __dc_gen__init__factory__poly_types__() if poly_types is __dc_gen__HAS_DEFAULT_FACTORY__ else poly_types
            self.needs_frame_guard_mask = needs_frame_guard_mask

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'stack',
                'locals',
                'ints',
                'floats',
                'types',
                'live',
                'poly_types',
                'needs_frame_guard_mask',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.stack)) is not None:
                parts.append(f"stack={s}")
            if (s := __dc_gen__short_repr__(self.locals)) is not None:
                parts.append(f"locals={s}")
            if (s := __dc_gen__short_repr__(self.ints)) is not None:
                parts.append(f"ints={s}")
            if (s := __dc_gen__short_repr__(self.floats)) is not None:
                parts.append(f"floats={s}")
            if (s := __dc_gen__short_repr__(self.types)) is not None:
                parts.append(f"types={s}")
            if (s := __dc_gen__short_repr__(self.live)) is not None:
                parts.append(f"live={s}")
            if (s := __dc_gen__short_repr__(self.poly_types)) is not None:
                parts.append(f"poly_types={s}")
            parts.append(f"needs_frame_guard_mask={self.needs_frame_guard_mask!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='52a43d24830e28478baf1955eb2ba9354d3523d4',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('is_ptr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('mir_"
            "const', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,)"
            ", (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.deoptvm', 'ConstEntry'),
    ),
)
def _process_dataclass__52a43d24830e28478baf1955eb2ba9354d3523d4():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__mir_const__ = __dc_gen__spec__.fields[2].default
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
                    self.is_ptr == other.is_ptr and
                    self.mir_const == other.mir_const
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('value', 'is_ptr', 'mir_const'))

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
                self.is_ptr,
                self.mir_const,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
            is_ptr,
            mir_const=__dc_gen__init__default__mir_const__,
        ):
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'is_ptr', is_ptr)
            __dc_gen__object_setattr__(self, 'mir_const', mir_const)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
                'is_ptr',
                'mir_const',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}, "
                f"is_ptr={self.is_ptr!r}, "
                f"mir_const={self.mir_const!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bf6500aad920c71b44f8918e3bc10f5799f24a68',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('site_id', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('loc_start', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('n_locs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('n_temps', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('code_off', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('code_len', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('set_none',), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.deoptvm', '_SiteMeta'),
    ),
)
def _process_dataclass__bf6500aad920c71b44f8918e3bc10f5799f24a68():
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
                    self.site_id == other.site_id and
                    self.loc_start == other.loc_start and
                    self.n_locs == other.n_locs and
                    self.n_temps == other.n_temps and
                    self.code_off == other.code_off and
                    self.code_len == other.code_len
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            site_id,
            loc_start,
            n_locs,
            n_temps,
            code_off,
            code_len,
        ):
            self.site_id = site_id
            self.loc_start = loc_start
            self.n_locs = n_locs
            self.n_temps = n_temps
            self.code_off = code_off
            self.code_len = code_len

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'site_id',
                'loc_start',
                'n_locs',
                'n_temps',
                'code_off',
                'code_len',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"site_id={self.site_id!r}, "
                f"loc_start={self.loc_start!r}, "
                f"n_locs={self.n_locs!r}, "
                f"n_temps={self.n_temps!r}, "
                f"code_off={self.code_off!r}, "
                f"code_len={self.code_len!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0cf21353e9826b93ce23a3b88afc5b36c5c09667',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('deps', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('watched_ops', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "check_deps_before', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('c"
            "old_deps_ops', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('cold_d"
            "eps_for_iter', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('skip_m"
            "on_ops', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), 'short'), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.depsplan', 'DepsPlan'),
    ),
)
def _process_dataclass__0cf21353e9826b93ce23a3b88afc5b36c5c09667():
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
                    self.deps == other.deps and
                    self.watched_ops == other.watched_ops and
                    self.check_deps_before == other.check_deps_before and
                    self.cold_deps_ops == other.cold_deps_ops and
                    self.cold_deps_for_iter == other.cold_deps_for_iter and
                    self.skip_mon_ops == other.skip_mon_ops
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('deps', 'watched_ops', 'check_deps_before', 'cold_deps_ops', 'cold_deps_for_iter', 'skip_mon_ops'))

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
                self.deps,
                self.watched_ops,
                self.check_deps_before,
                self.cold_deps_ops,
                self.cold_deps_for_iter,
                self.skip_mon_ops,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            deps,
            watched_ops,
            check_deps_before,
            cold_deps_ops,
            cold_deps_for_iter,
            skip_mon_ops,
        ):
            __dc_gen__object_setattr__(self, 'deps', deps)
            __dc_gen__object_setattr__(self, 'watched_ops', watched_ops)
            __dc_gen__object_setattr__(self, 'check_deps_before', check_deps_before)
            __dc_gen__object_setattr__(self, 'cold_deps_ops', cold_deps_ops)
            __dc_gen__object_setattr__(self, 'cold_deps_for_iter', cold_deps_for_iter)
            __dc_gen__object_setattr__(self, 'skip_mon_ops', skip_mon_ops)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'deps',
                'watched_ops',
                'check_deps_before',
                'cold_deps_ops',
                'cold_deps_for_iter',
                'skip_mon_ops',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.deps)) is not None:
                parts.append(f"deps={s}")
            if (s := __dc_gen__short_repr__(self.watched_ops)) is not None:
                parts.append(f"watched_ops={s}")
            if (s := __dc_gen__short_repr__(self.check_deps_before)) is not None:
                parts.append(f"check_deps_before={s}")
            if (s := __dc_gen__short_repr__(self.cold_deps_ops)) is not None:
                parts.append(f"cold_deps_ops={s}")
            if (s := __dc_gen__short_repr__(self.cold_deps_for_iter)) is not None:
                parts.append(f"cold_deps_for_iter={s}")
            if (s := __dc_gen__short_repr__(self.skip_mon_ops)) is not None:
                parts.append(f"skip_mon_ops={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4318bd943d7d920daf7da6a30c5d69e65168d140',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('max_locals', True, True, None, True, True, None, False, None), 'instance', 'value', Fa"
            "lse), (('max_blocks', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('ma"
            "x_machine_bytes', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('unboxe"
            "d_max_machine_bytes', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('ma"
            "x_args', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,)"
            ", (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.framelessplan', 'FramelessConfig'),
    ),
)
def _process_dataclass__4318bd943d7d920daf7da6a30c5d69e65168d140():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__max_args__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__max_blocks__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__max_locals__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__max_machine_bytes__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__unboxed_max_machine_bytes__ = __dc_gen__spec__.fields[3].default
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
                    self.max_locals == other.max_locals and
                    self.max_blocks == other.max_blocks and
                    self.max_machine_bytes == other.max_machine_bytes and
                    self.unboxed_max_machine_bytes == other.unboxed_max_machine_bytes and
                    self.max_args == other.max_args
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('max_locals', 'max_blocks', 'max_machine_bytes', 'unboxed_max_machine_bytes', 'max_args'))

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
                self.max_locals,
                self.max_blocks,
                self.max_machine_bytes,
                self.unboxed_max_machine_bytes,
                self.max_args,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            max_locals=__dc_gen__init__default__max_locals__,
            max_blocks=__dc_gen__init__default__max_blocks__,
            max_machine_bytes=__dc_gen__init__default__max_machine_bytes__,
            unboxed_max_machine_bytes=__dc_gen__init__default__unboxed_max_machine_bytes__,
            max_args=__dc_gen__init__default__max_args__,
        ):
            __dc_gen__object_setattr__(self, 'max_locals', max_locals)
            __dc_gen__object_setattr__(self, 'max_blocks', max_blocks)
            __dc_gen__object_setattr__(self, 'max_machine_bytes', max_machine_bytes)
            __dc_gen__object_setattr__(self, 'unboxed_max_machine_bytes', unboxed_max_machine_bytes)
            __dc_gen__object_setattr__(self, 'max_args', max_args)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'max_locals',
                'max_blocks',
                'max_machine_bytes',
                'unboxed_max_machine_bytes',
                'max_args',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"max_locals={self.max_locals!r}, "
                f"max_blocks={self.max_blocks!r}, "
                f"max_machine_bytes={self.max_machine_bytes!r}, "
                f"unboxed_max_machine_bytes={self.unboxed_max_machine_bytes!r}, "
                f"max_args={self.max_args!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3d87b236baa5e689594dae600f7a482dbf32e6e2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('multi_kind', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('out_reps', True, True, None, True, False, None, False, None), 'instance', 'missing', False), "
            "(('shape_hash', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('shape"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ctor_slots', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('skip_ops', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.framelessplan', 'MultiRetPlan'),
    ),
)
def _process_dataclass__3d87b236baa5e689594dae600f7a482dbf32e6e2():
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
                    self.multi_kind == other.multi_kind and
                    self.out_reps == other.out_reps and
                    self.shape_hash == other.shape_hash and
                    self.shape == other.shape and
                    self.ctor_slots == other.ctor_slots and
                    self.skip_ops == other.skip_ops
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('multi_kind', 'out_reps', 'shape_hash', 'shape', 'ctor_slots', 'skip_ops'))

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
                self.multi_kind,
                self.out_reps,
                self.shape_hash,
                self.shape,
                self.ctor_slots,
                self.skip_ops,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            multi_kind,
            out_reps,
            shape_hash,
            shape,
            ctor_slots,
            skip_ops,
        ):
            __dc_gen__object_setattr__(self, 'multi_kind', multi_kind)
            __dc_gen__object_setattr__(self, 'out_reps', out_reps)
            __dc_gen__object_setattr__(self, 'shape_hash', shape_hash)
            __dc_gen__object_setattr__(self, 'shape', shape)
            __dc_gen__object_setattr__(self, 'ctor_slots', ctor_slots)
            __dc_gen__object_setattr__(self, 'skip_ops', skip_ops)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'multi_kind',
                'out_reps',
                'shape_hash',
                'shape',
                'ctor_slots',
                'skip_ops',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"multi_kind={self.multi_kind!r}, "
                f"out_reps={self.out_reps!r}, "
                f"shape_hash={self.shape_hash!r}, "
                f"shape={self.shape!r}, "
                f"ctor_slots={self.ctor_slots!r}, "
                f"skip_ops={self.skip_ops!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='75cd9e18c24470c2df325b4f24df7eb68f654e66',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('mir', True, True, None, True, False, None, False, None), 'instance', 'missing', 'shor"
            "t'), (('assets', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('ad"
            "dr', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('exc', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('instr', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'missing', 'short'), (('state', True, True, None, True, False,"
            " None, False, None), 'instance', 'missing', 'short'), (('depth', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, False), ((), (), False,"
            " False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.generic', '_At'),
    ),
)
def _process_dataclass__75cd9e18c24470c2df325b4f24df7eb68f654e66():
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
                    self.mir == other.mir and
                    self.assets == other.assets and
                    self.addr == other.addr and
                    self.exc == other.exc and
                    self.instr == other.instr and
                    self.state == other.state and
                    self.depth == other.depth
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('mir', 'assets', 'addr', 'exc', 'instr', 'state', 'depth'))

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
                self.mir,
                self.assets,
                self.addr,
                self.exc,
                self.instr,
                self.state,
                self.depth,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            mir,
            assets,
            addr,
            exc,
            instr,
            state,
            depth,
        ):
            __dc_gen__object_setattr__(self, 'mir', mir)
            __dc_gen__object_setattr__(self, 'assets', assets)
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'exc', exc)
            __dc_gen__object_setattr__(self, 'instr', instr)
            __dc_gen__object_setattr__(self, 'state', state)
            __dc_gen__object_setattr__(self, 'depth', depth)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'mir',
                'assets',
                'addr',
                'exc',
                'instr',
                'state',
                'depth',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.mir)) is not None:
                parts.append(f"mir={s}")
            if (s := __dc_gen__short_repr__(self.assets)) is not None:
                parts.append(f"assets={s}")
            if (s := __dc_gen__short_repr__(self.addr)) is not None:
                parts.append(f"addr={s}")
            if (s := __dc_gen__short_repr__(self.exc)) is not None:
                parts.append(f"exc={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"depth={self.depth!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ae752400808d934a9b85d91bb00cdf03f2d53b6d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('miss_store', True, True, None, True, True, None, False, None), 'instance', 'value', 's"
            "hort'), (('callee_stores', True, True, None, True, True, None, False, None), 'instance', 'value', 'short')"
            ", (('unboxed_sig_cache', True, True, None, True, True, None, False, None), 'instance', 'value', 'short')),"
            " False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,),"
            " (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.inputs', 'LowerFeedback'),
    ),
)
def _process_dataclass__ae752400808d934a9b85d91bb00cdf03f2d53b6d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__callee_stores__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__miss_store__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__unboxed_sig_cache__ = __dc_gen__spec__.fields[2].default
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
                    self.miss_store == other.miss_store and
                    self.callee_stores == other.callee_stores and
                    self.unboxed_sig_cache == other.unboxed_sig_cache
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('miss_store', 'callee_stores', 'unboxed_sig_cache'))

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
                self.miss_store,
                self.callee_stores,
                self.unboxed_sig_cache,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            miss_store=__dc_gen__init__default__miss_store__,
            callee_stores=__dc_gen__init__default__callee_stores__,
            unboxed_sig_cache=__dc_gen__init__default__unboxed_sig_cache__,
        ):
            __dc_gen__object_setattr__(self, 'miss_store', miss_store)
            __dc_gen__object_setattr__(self, 'callee_stores', callee_stores)
            __dc_gen__object_setattr__(self, 'unboxed_sig_cache', unboxed_sig_cache)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'miss_store',
                'callee_stores',
                'unboxed_sig_cache',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.miss_store)) is not None:
                parts.append(f"miss_store={s}")
            if (s := __dc_gen__short_repr__(self.callee_stores)) is not None:
                parts.append(f"callee_stores={s}")
            if (s := __dc_gen__short_repr__(self.unboxed_sig_cache)) is not None:
                parts.append(f"unboxed_sig_cache={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a16343f0f5c47a138b1ecf222edd9d93a298d7bf',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('notes', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'"
            "), (('header', True, True, None, True, True, None, False, None), 'instance', 'value', 'or_none'), (('site_"
            "plans', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('direct_entries"
            "', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('direct_phis', True, T"
            "rue, None, True, True, None, False, None), 'instance', 'value', False), (('use_deps', True, True, None, Tr"
            "ue, True, None, False, None), 'instance', 'value', False), (('arch', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'value', 'or_none'), (('fast', True, True, None, True, True, None, False, None), "
            "'instance', 'value', False), (('relocating', True, True, None, True, True, None, False, None), 'instance',"
            " 'value', False), (('check_abort', True, True, None, True, True, None, False, None), 'instance', 'value', "
            "'or_none')), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False"
            ",), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.inputs', 'LowerOptions'),
    ),
)
def _process_dataclass__a16343f0f5c47a138b1ecf222edd9d93a298d7bf():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__arch__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__check_abort__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__direct_entries__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__direct_phis__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__fast__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__header__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__notes__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__relocating__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__site_plans__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__use_deps__ = __dc_gen__spec__.fields[5].default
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
                    self.notes == other.notes and
                    self.header == other.header and
                    self.site_plans == other.site_plans and
                    self.direct_entries == other.direct_entries and
                    self.direct_phis == other.direct_phis and
                    self.use_deps == other.use_deps and
                    self.arch == other.arch and
                    self.fast == other.fast and
                    self.relocating == other.relocating and
                    self.check_abort == other.check_abort
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('notes', 'header', 'site_plans', 'direct_entries', 'direct_phis', 'use_deps', 'arch', 'fast', 'relocating', 'check_abort'))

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
                self.notes,
                self.header,
                self.site_plans,
                self.direct_entries,
                self.direct_phis,
                self.use_deps,
                self.arch,
                self.fast,
                self.relocating,
                self.check_abort,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            notes=__dc_gen__init__default__notes__,
            header=__dc_gen__init__default__header__,
            site_plans=__dc_gen__init__default__site_plans__,
            direct_entries=__dc_gen__init__default__direct_entries__,
            direct_phis=__dc_gen__init__default__direct_phis__,
            use_deps=__dc_gen__init__default__use_deps__,
            arch=__dc_gen__init__default__arch__,
            fast=__dc_gen__init__default__fast__,
            relocating=__dc_gen__init__default__relocating__,
            check_abort=__dc_gen__init__default__check_abort__,
        ):
            __dc_gen__object_setattr__(self, 'notes', notes)
            __dc_gen__object_setattr__(self, 'header', header)
            __dc_gen__object_setattr__(self, 'site_plans', site_plans)
            __dc_gen__object_setattr__(self, 'direct_entries', direct_entries)
            __dc_gen__object_setattr__(self, 'direct_phis', direct_phis)
            __dc_gen__object_setattr__(self, 'use_deps', use_deps)
            __dc_gen__object_setattr__(self, 'arch', arch)
            __dc_gen__object_setattr__(self, 'fast', fast)
            __dc_gen__object_setattr__(self, 'relocating', relocating)
            __dc_gen__object_setattr__(self, 'check_abort', check_abort)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'notes',
                'header',
                'site_plans',
                'direct_entries',
                'direct_phis',
                'use_deps',
                'arch',
                'fast',
                'relocating',
                'check_abort',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.notes)) is not None:
                parts.append(f"notes={s}")
            if (v := self.header) is not None:
                parts.append(f"header={v!r}")
            if (s := __dc_gen__short_repr__(self.site_plans)) is not None:
                parts.append(f"site_plans={s}")
            parts.append(f"direct_entries={self.direct_entries!r}")
            parts.append(f"direct_phis={self.direct_phis!r}")
            parts.append(f"use_deps={self.use_deps!r}")
            if (v := self.arch) is not None:
                parts.append(f"arch={v!r}")
            parts.append(f"fast={self.fast!r}")
            parts.append(f"relocating={self.relocating!r}")
            if (v := self.check_abort) is not None:
                parts.append(f"check_abort={v!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2e426a41fcb7044afe5fe29ec567dcf8aab2b96b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('graph', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('code', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('help"
            "ers', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('name', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add'"
            ",), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.inputs', 'LowerTarget'),
    ),
)
def _process_dataclass__2e426a41fcb7044afe5fe29ec567dcf8aab2b96b():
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
                    self.graph == other.graph and
                    self.code == other.code and
                    self.helpers == other.helpers and
                    self.name == other.name
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('graph', 'code', 'helpers', 'name'))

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
                self.graph,
                self.code,
                self.helpers,
                self.name,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            graph,
            code,
            helpers,
            name,
        ):
            __dc_gen__object_setattr__(self, 'graph', graph)
            __dc_gen__object_setattr__(self, 'code', code)
            __dc_gen__object_setattr__(self, 'helpers', helpers)
            __dc_gen__object_setattr__(self, 'name', name)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'graph',
                'code',
                'helpers',
                'name',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.graph)) is not None:
                parts.append(f"graph={s}")
            parts.append(f"code={self.code!r}")
            if (s := __dc_gen__short_repr__(self.helpers)) is not None:
                parts.append(f"helpers={s}")
            parts.append(f"name={self.name!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='35e6b6507255177ca78a4f2351dbaf9182d72481',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('frameless', True, True, None, True, True, None, False, None), 'instance', 'value', Fal"
            "se), (('coro_start', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('u"
            "nboxed_sig', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('force_leave"
            "', True, True, None, True, True, None, False, None), 'instance', 'value', 'or_none'), (('force_side', True"
            ", True, None, True, True, None, False, None), 'instance', 'value', 'or_none')), False), ((False,), (), ('a"
            "dd',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.inputs', 'LowerVariant'),
    ),
)
def _process_dataclass__35e6b6507255177ca78a4f2351dbaf9182d72481():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__coro_start__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__force_leave__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__force_side__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__frameless__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__unboxed_sig__ = __dc_gen__spec__.fields[2].default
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
                    self.frameless == other.frameless and
                    self.coro_start == other.coro_start and
                    self.unboxed_sig == other.unboxed_sig and
                    self.force_leave == other.force_leave and
                    self.force_side == other.force_side
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('frameless', 'coro_start', 'unboxed_sig', 'force_leave', 'force_side'))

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
                self.frameless,
                self.coro_start,
                self.unboxed_sig,
                self.force_leave,
                self.force_side,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            frameless=__dc_gen__init__default__frameless__,
            coro_start=__dc_gen__init__default__coro_start__,
            unboxed_sig=__dc_gen__init__default__unboxed_sig__,
            force_leave=__dc_gen__init__default__force_leave__,
            force_side=__dc_gen__init__default__force_side__,
        ):
            __dc_gen__object_setattr__(self, 'frameless', frameless)
            __dc_gen__object_setattr__(self, 'coro_start', coro_start)
            __dc_gen__object_setattr__(self, 'unboxed_sig', unboxed_sig)
            __dc_gen__object_setattr__(self, 'force_leave', force_leave)
            __dc_gen__object_setattr__(self, 'force_side', force_side)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'frameless',
                'coro_start',
                'unboxed_sig',
                'force_leave',
                'force_side',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"frameless={self.frameless!r}")
            if (s := __dc_gen__short_repr__(self.coro_start)) is not None:
                parts.append(f"coro_start={s}")
            parts.append(f"unboxed_sig={self.unboxed_sig!r}")
            if (v := self.force_leave) is not None:
                parts.append(f"force_leave={v!r}")
            if (v := self.force_side) is not None:
                parts.append(f"force_side={v!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='234cf71e556162e00ab888fe68447161f73b16b2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('instr', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('depth', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('exh"
            "austed', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('body', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('exhausted_at', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', 'short'), (('body_at', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', 'short'), (('kind', True, True, None, True, False, N"
            "one, False, None), 'instance', 'missing', 'or_none'), (('raised', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'missing', False), (('flush', True, True, None, True, False, None, False, None), 'i"
            "nstance', 'missing', 'short'), (('iter_ref', True, True, None, True, False, None, False, None), 'instance'"
            ", 'value', 'or_none'), (('idx_slot', True, True, None, True, False, None, False, None), 'instance', 'value"
            "', 'or_none'), (('next_slot', True, True, None, True, False, None, False, None), 'instance', 'value', 'or_"
            "none'), (('callee_generic', True, True, None, True, False, None, False, None), 'instance', 'value', 'short"
            "'), (('state', True, True, None, True, False, None, False, None), 'instance', 'value', 'short')), False), "
            "((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.loops', 'Step'),
    ),
)
def _process_dataclass__234cf71e556162e00ab888fe68447161f73b16b2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__callee_generic__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__idx_slot__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__iter_ref__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__next_slot__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[13].default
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
                    self.depth == other.depth and
                    self.exhausted == other.exhausted and
                    self.body == other.body and
                    self.exhausted_at == other.exhausted_at and
                    self.body_at == other.body_at and
                    self.kind == other.kind and
                    self.raised == other.raised and
                    self.flush == other.flush and
                    self.iter_ref == other.iter_ref and
                    self.idx_slot == other.idx_slot and
                    self.next_slot == other.next_slot and
                    self.callee_generic == other.callee_generic and
                    self.state == other.state
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('instr', 'depth', 'exhausted', 'body', 'exhausted_at', 'body_at', 'kind', 'raised', 'flush', 'iter_ref', 'idx_slot', 'next_slot', 'callee_generic', 'state'))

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
                self.depth,
                self.exhausted,
                self.body,
                self.exhausted_at,
                self.body_at,
                self.kind,
                self.raised,
                self.flush,
                self.iter_ref,
                self.idx_slot,
                self.next_slot,
                self.callee_generic,
                self.state,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            instr,
            depth,
            exhausted,
            body,
            exhausted_at,
            body_at,
            kind,
            raised,
            flush,
            iter_ref=__dc_gen__init__default__iter_ref__,
            idx_slot=__dc_gen__init__default__idx_slot__,
            next_slot=__dc_gen__init__default__next_slot__,
            callee_generic=__dc_gen__init__default__callee_generic__,
            state=__dc_gen__init__default__state__,
        ):
            __dc_gen__object_setattr__(self, 'instr', instr)
            __dc_gen__object_setattr__(self, 'depth', depth)
            __dc_gen__object_setattr__(self, 'exhausted', exhausted)
            __dc_gen__object_setattr__(self, 'body', body)
            __dc_gen__object_setattr__(self, 'exhausted_at', exhausted_at)
            __dc_gen__object_setattr__(self, 'body_at', body_at)
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'raised', raised)
            __dc_gen__object_setattr__(self, 'flush', flush)
            __dc_gen__object_setattr__(self, 'iter_ref', iter_ref)
            __dc_gen__object_setattr__(self, 'idx_slot', idx_slot)
            __dc_gen__object_setattr__(self, 'next_slot', next_slot)
            __dc_gen__object_setattr__(self, 'callee_generic', callee_generic)
            __dc_gen__object_setattr__(self, 'state', state)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'instr',
                'depth',
                'exhausted',
                'body',
                'exhausted_at',
                'body_at',
                'kind',
                'raised',
                'flush',
                'iter_ref',
                'idx_slot',
                'next_slot',
                'callee_generic',
                'state',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"depth={self.depth!r}")
            parts.append(f"exhausted={self.exhausted!r}")
            parts.append(f"body={self.body!r}")
            if (s := __dc_gen__short_repr__(self.exhausted_at)) is not None:
                parts.append(f"exhausted_at={s}")
            if (s := __dc_gen__short_repr__(self.body_at)) is not None:
                parts.append(f"body_at={s}")
            if (v := self.kind) is not None:
                parts.append(f"kind={v!r}")
            parts.append(f"raised={self.raised!r}")
            if (s := __dc_gen__short_repr__(self.flush)) is not None:
                parts.append(f"flush={s}")
            if (v := self.iter_ref) is not None:
                parts.append(f"iter_ref={v!r}")
            if (v := self.idx_slot) is not None:
                parts.append(f"idx_slot={v!r}")
            if (v := self.next_slot) is not None:
                parts.append(f"next_slot={v!r}")
            if (s := __dc_gen__short_repr__(self.callee_generic)) is not None:
                parts.append(f"callee_generic={s}")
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
    installer_sha1='0be833150f01b6e6bbee6b8f577ac2fe32c82829',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('label', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('instr', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('sta"
            "te', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,"
            "), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.lowerrecords', 'FlErrTramp'),
    ),
)
def _process_dataclass__0be833150f01b6e6bbee6b8f577ac2fe32c82829():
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
                    self.label == other.label and
                    self.instr == other.instr and
                    self.state == other.state
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('label', 'instr', 'state'))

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
                self.label,
                self.instr,
                self.state,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            label,
            instr,
            state,
        ):
            __dc_gen__object_setattr__(self, 'label', label)
            __dc_gen__object_setattr__(self, 'instr', instr)
            __dc_gen__object_setattr__(self, 'state', state)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'label',
                'instr',
                'state',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"label={self.label!r}")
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
    installer_sha1='c81004b1098bf3a1ef05a2396aa85301401e53d9',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('label', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('state', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('hel"
            "d', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('refill', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', 'or_none'), (('miss_targets', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('add',), "
            "(False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.lowerrecords', 'LeavingRecord'),
    ),
)
def _process_dataclass__c81004b1098bf3a1ef05a2396aa85301401e53d9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__miss_targets__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__refill__ = __dc_gen__spec__.fields[3].default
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
                    self.label == other.label and
                    self.state == other.state and
                    self.held == other.held and
                    self.refill == other.refill and
                    self.miss_targets == other.miss_targets
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('label', 'state', 'held', 'refill', 'miss_targets'))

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
                self.label,
                self.state,
                self.held,
                self.refill,
                self.miss_targets,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            label,
            state,
            held,
            refill=__dc_gen__init__default__refill__,
            miss_targets=__dc_gen__init__default__miss_targets__,
        ):
            __dc_gen__object_setattr__(self, 'label', label)
            __dc_gen__object_setattr__(self, 'state', state)
            __dc_gen__object_setattr__(self, 'held', held)
            __dc_gen__object_setattr__(self, 'refill', refill)
            __dc_gen__object_setattr__(self, 'miss_targets', miss_targets)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'label',
                'state',
                'held',
                'refill',
                'miss_targets',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"label={self.label!r}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.held)) is not None:
                parts.append(f"held={s}")
            if (v := self.refill) is not None:
                parts.append(f"refill={v!r}")
            if (s := __dc_gen__short_repr__(self.miss_targets)) is not None:
                parts.append(f"miss_targets={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4a03e451c1ddf1a54e3da82d4a7ff1908bd4beb5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('helper_name', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('word_addr', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('obj_val', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('extra_"
            "word', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('is_sr', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), "
            "(False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.lowerrecords', 'MissTarget'),
    ),
)
def _process_dataclass__4a03e451c1ddf1a54e3da82d4a7ff1908bd4beb5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__extra_word__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__is_sr__ = __dc_gen__spec__.fields[4].default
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
                    self.helper_name == other.helper_name and
                    self.word_addr == other.word_addr and
                    self.obj_val == other.obj_val and
                    self.extra_word == other.extra_word and
                    self.is_sr == other.is_sr
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('helper_name', 'word_addr', 'obj_val', 'extra_word', 'is_sr'))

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
                self.helper_name,
                self.word_addr,
                self.obj_val,
                self.extra_word,
                self.is_sr,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            helper_name,
            word_addr,
            obj_val,
            extra_word=__dc_gen__init__default__extra_word__,
            is_sr=__dc_gen__init__default__is_sr__,
        ):
            __dc_gen__object_setattr__(self, 'helper_name', helper_name)
            __dc_gen__object_setattr__(self, 'word_addr', word_addr)
            __dc_gen__object_setattr__(self, 'obj_val', obj_val)
            __dc_gen__object_setattr__(self, 'extra_word', extra_word)
            __dc_gen__object_setattr__(self, 'is_sr', is_sr)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'helper_name',
                'word_addr',
                'obj_val',
                'extra_word',
                'is_sr',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"helper_name={self.helper_name!r}, "
                f"word_addr={self.word_addr!r}, "
                f"obj_val={self.obj_val!r}, "
                f"extra_word={self.extra_word!r}, "
                f"is_sr={self.is_sr!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='eb185b22a55072a184864f7f77728500807847bb',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('label', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('targets', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('b"
            "ase_miss', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.lowerrecords', 'MissTramp'),
    ),
)
def _process_dataclass__eb185b22a55072a184864f7f77728500807847bb():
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
                    self.label == other.label and
                    self.targets == other.targets and
                    self.base_miss == other.base_miss
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('label', 'targets', 'base_miss'))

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
                self.label,
                self.targets,
                self.base_miss,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            label,
            targets,
            base_miss,
        ):
            __dc_gen__object_setattr__(self, 'label', label)
            __dc_gen__object_setattr__(self, 'targets', targets)
            __dc_gen__object_setattr__(self, 'base_miss', base_miss)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'label',
                'targets',
                'base_miss',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"label={self.label!r}")
            if (s := __dc_gen__short_repr__(self.targets)) is not None:
                parts.append(f"targets={s}")
            parts.append(f"base_miss={self.base_miss!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7ad55e861b0135617a9e30896493bd20c81ae04c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('label', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('handler', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('dep"
            "th', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('offset', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False), (('traceback', True, True, None"
            ", True, False, None, False, None), 'instance', 'value', False), (('restored', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.lowerrecords', 'PadSpec'),
    ),
)
def _process_dataclass__7ad55e861b0135617a9e30896493bd20c81ae04c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__restored__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__traceback__ = __dc_gen__spec__.fields[4].default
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
                    self.label == other.label and
                    self.handler == other.handler and
                    self.depth == other.depth and
                    self.offset == other.offset and
                    self.traceback == other.traceback and
                    self.restored == other.restored
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('label', 'handler', 'depth', 'offset', 'traceback', 'restored'))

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
                self.label,
                self.handler,
                self.depth,
                self.offset,
                self.traceback,
                self.restored,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            label,
            handler,
            depth,
            offset,
            traceback=__dc_gen__init__default__traceback__,
            restored=__dc_gen__init__default__restored__,
        ):
            __dc_gen__object_setattr__(self, 'label', label)
            __dc_gen__object_setattr__(self, 'handler', handler)
            __dc_gen__object_setattr__(self, 'depth', depth)
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'traceback', traceback)
            __dc_gen__object_setattr__(self, 'restored', restored)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'label',
                'handler',
                'depth',
                'offset',
                'traceback',
                'restored',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"label={self.label!r}, "
                f"handler={self.handler!r}, "
                f"depth={self.depth!r}, "
                f"offset={self.offset!r}, "
                f"traceback={self.traceback!r}, "
                f"restored={self.restored!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ce7a8b6c62484a031778982c47aea0d4d8c035cc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('globals_addr', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False), (('builtins_addr', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('name_addr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'cell', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False"
            ",), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.lowerrecords', 'RefillSpec'),
    ),
)
def _process_dataclass__ce7a8b6c62484a031778982c47aea0d4d8c035cc():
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
                    self.globals_addr == other.globals_addr and
                    self.builtins_addr == other.builtins_addr and
                    self.name_addr == other.name_addr and
                    self.cell == other.cell
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('globals_addr', 'builtins_addr', 'name_addr', 'cell'))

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
                self.globals_addr,
                self.builtins_addr,
                self.name_addr,
                self.cell,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            globals_addr,
            builtins_addr,
            name_addr,
            cell,
        ):
            __dc_gen__object_setattr__(self, 'globals_addr', globals_addr)
            __dc_gen__object_setattr__(self, 'builtins_addr', builtins_addr)
            __dc_gen__object_setattr__(self, 'name_addr', name_addr)
            __dc_gen__object_setattr__(self, 'cell', cell)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'globals_addr',
                'builtins_addr',
                'name_addr',
                'cell',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"globals_addr={self.globals_addr!r}, "
                f"builtins_addr={self.builtins_addr!r}, "
                f"name_addr={self.name_addr!r}, "
                f"cell={self.cell!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='120c883c83a7f715c9423b282678493be8eb3497',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('idx', True, True, None, True, False, None, False, None), 'instance', 'factory', 'sho"
            "rt'), (('end', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('rang"
            "e_cur', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('range_rem',"
            " True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('range_step', True,"
            " True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('dict_pos', True, True, N"
            "one, True, False, None, False, None), 'instance', 'factory', 'short'), (('dict_used', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'factory', 'short'), (('dict_rem', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'factory', 'short'), (('set_pos', True, True, None, True, False, None, "
            "False, None), 'instance', 'factory', 'short'), (('set_used', True, True, None, True, False, None, False, N"
            "one), 'instance', 'factory', 'short'), (('set_rem', True, True, None, True, False, None, False, None), 'in"
            "stance', 'factory', 'short'), (('enum_idx_home', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'value', False), (('dict_val_home', True, True, None, True, False, None, False, None), 'instance', '"
            "value', False), (('zip_val_homes', True, True, None, True, False, None, False, None), 'instance', 'factory"
            "', 'short'), (('zip_range', True, True, None, True, False, None, False, None), 'instance', 'factory', 'sho"
            "rt'), (('range_idx_home', True, True, None, True, False, None, False, None), 'instance', 'value', False), "
            "(('float_iter_home', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fals"
            "e), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,),"
            " (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.lowerrecords', 'VirtualIterHomes'),
    ),
)
def _process_dataclass__120c883c83a7f715c9423b282678493be8eb3497():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__dict_val_home__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__enum_idx_home__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__float_iter_home__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__range_idx_home__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__factory__dict_pos__ = __dc_gen__spec__.fields[5].default_factory
        __dc_gen__init__factory__dict_rem__ = __dc_gen__spec__.fields[7].default_factory
        __dc_gen__init__factory__dict_used__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__end__ = __dc_gen__spec__.fields[1].default_factory
        __dc_gen__init__factory__idx__ = __dc_gen__spec__.fields[0].default_factory
        __dc_gen__init__factory__range_cur__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__init__factory__range_rem__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__range_step__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__init__factory__set_pos__ = __dc_gen__spec__.fields[8].default_factory
        __dc_gen__init__factory__set_rem__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory__set_used__ = __dc_gen__spec__.fields[9].default_factory
        __dc_gen__init__factory__zip_range__ = __dc_gen__spec__.fields[14].default_factory
        __dc_gen__init__factory__zip_val_homes__ = __dc_gen__spec__.fields[13].default_factory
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
                    self.idx == other.idx and
                    self.end == other.end and
                    self.range_cur == other.range_cur and
                    self.range_rem == other.range_rem and
                    self.range_step == other.range_step and
                    self.dict_pos == other.dict_pos and
                    self.dict_used == other.dict_used and
                    self.dict_rem == other.dict_rem and
                    self.set_pos == other.set_pos and
                    self.set_used == other.set_used and
                    self.set_rem == other.set_rem and
                    self.enum_idx_home == other.enum_idx_home and
                    self.dict_val_home == other.dict_val_home and
                    self.zip_val_homes == other.zip_val_homes and
                    self.zip_range == other.zip_range and
                    self.range_idx_home == other.range_idx_home and
                    self.float_iter_home == other.float_iter_home
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            idx=__dc_gen__HAS_DEFAULT_FACTORY__,
            end=__dc_gen__HAS_DEFAULT_FACTORY__,
            range_cur=__dc_gen__HAS_DEFAULT_FACTORY__,
            range_rem=__dc_gen__HAS_DEFAULT_FACTORY__,
            range_step=__dc_gen__HAS_DEFAULT_FACTORY__,
            dict_pos=__dc_gen__HAS_DEFAULT_FACTORY__,
            dict_used=__dc_gen__HAS_DEFAULT_FACTORY__,
            dict_rem=__dc_gen__HAS_DEFAULT_FACTORY__,
            set_pos=__dc_gen__HAS_DEFAULT_FACTORY__,
            set_used=__dc_gen__HAS_DEFAULT_FACTORY__,
            set_rem=__dc_gen__HAS_DEFAULT_FACTORY__,
            enum_idx_home=__dc_gen__init__default__enum_idx_home__,
            dict_val_home=__dc_gen__init__default__dict_val_home__,
            zip_val_homes=__dc_gen__HAS_DEFAULT_FACTORY__,
            zip_range=__dc_gen__HAS_DEFAULT_FACTORY__,
            range_idx_home=__dc_gen__init__default__range_idx_home__,
            float_iter_home=__dc_gen__init__default__float_iter_home__,
        ):
            self.idx = __dc_gen__init__factory__idx__() if idx is __dc_gen__HAS_DEFAULT_FACTORY__ else idx
            self.end = __dc_gen__init__factory__end__() if end is __dc_gen__HAS_DEFAULT_FACTORY__ else end
            self.range_cur = __dc_gen__init__factory__range_cur__() if range_cur is __dc_gen__HAS_DEFAULT_FACTORY__ else range_cur
            self.range_rem = __dc_gen__init__factory__range_rem__() if range_rem is __dc_gen__HAS_DEFAULT_FACTORY__ else range_rem
            self.range_step = __dc_gen__init__factory__range_step__() if range_step is __dc_gen__HAS_DEFAULT_FACTORY__ else range_step
            self.dict_pos = __dc_gen__init__factory__dict_pos__() if dict_pos is __dc_gen__HAS_DEFAULT_FACTORY__ else dict_pos
            self.dict_used = __dc_gen__init__factory__dict_used__() if dict_used is __dc_gen__HAS_DEFAULT_FACTORY__ else dict_used
            self.dict_rem = __dc_gen__init__factory__dict_rem__() if dict_rem is __dc_gen__HAS_DEFAULT_FACTORY__ else dict_rem
            self.set_pos = __dc_gen__init__factory__set_pos__() if set_pos is __dc_gen__HAS_DEFAULT_FACTORY__ else set_pos
            self.set_used = __dc_gen__init__factory__set_used__() if set_used is __dc_gen__HAS_DEFAULT_FACTORY__ else set_used
            self.set_rem = __dc_gen__init__factory__set_rem__() if set_rem is __dc_gen__HAS_DEFAULT_FACTORY__ else set_rem
            self.enum_idx_home = enum_idx_home
            self.dict_val_home = dict_val_home
            self.zip_val_homes = __dc_gen__init__factory__zip_val_homes__() if zip_val_homes is __dc_gen__HAS_DEFAULT_FACTORY__ else zip_val_homes
            self.zip_range = __dc_gen__init__factory__zip_range__() if zip_range is __dc_gen__HAS_DEFAULT_FACTORY__ else zip_range
            self.range_idx_home = range_idx_home
            self.float_iter_home = float_iter_home

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'idx',
                'end',
                'range_cur',
                'range_rem',
                'range_step',
                'dict_pos',
                'dict_used',
                'dict_rem',
                'set_pos',
                'set_used',
                'set_rem',
                'enum_idx_home',
                'dict_val_home',
                'zip_val_homes',
                'zip_range',
                'range_idx_home',
                'float_iter_home',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.idx)) is not None:
                parts.append(f"idx={s}")
            if (s := __dc_gen__short_repr__(self.end)) is not None:
                parts.append(f"end={s}")
            if (s := __dc_gen__short_repr__(self.range_cur)) is not None:
                parts.append(f"range_cur={s}")
            if (s := __dc_gen__short_repr__(self.range_rem)) is not None:
                parts.append(f"range_rem={s}")
            if (s := __dc_gen__short_repr__(self.range_step)) is not None:
                parts.append(f"range_step={s}")
            if (s := __dc_gen__short_repr__(self.dict_pos)) is not None:
                parts.append(f"dict_pos={s}")
            if (s := __dc_gen__short_repr__(self.dict_used)) is not None:
                parts.append(f"dict_used={s}")
            if (s := __dc_gen__short_repr__(self.dict_rem)) is not None:
                parts.append(f"dict_rem={s}")
            if (s := __dc_gen__short_repr__(self.set_pos)) is not None:
                parts.append(f"set_pos={s}")
            if (s := __dc_gen__short_repr__(self.set_used)) is not None:
                parts.append(f"set_used={s}")
            if (s := __dc_gen__short_repr__(self.set_rem)) is not None:
                parts.append(f"set_rem={s}")
            parts.append(f"enum_idx_home={self.enum_idx_home!r}")
            parts.append(f"dict_val_home={self.dict_val_home!r}")
            if (s := __dc_gen__short_repr__(self.zip_val_homes)) is not None:
                parts.append(f"zip_val_homes={s}")
            if (s := __dc_gen__short_repr__(self.zip_range)) is not None:
                parts.append(f"zip_range={s}")
            parts.append(f"range_idx_home={self.range_idx_home!r}")
            parts.append(f"float_iter_home={self.float_iter_home!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='891abc759fda0c3b3aba667c91488b2629759c44',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('label', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('vtis', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('owne"
            "d_vrs', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('drops', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('base_label', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',),"
            " (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.lowerrecords', 'VtiErrTramp'),
    ),
)
def _process_dataclass__891abc759fda0c3b3aba667c91488b2629759c44():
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
                    self.label == other.label and
                    self.vtis == other.vtis and
                    self.owned_vrs == other.owned_vrs and
                    self.drops == other.drops and
                    self.base_label == other.base_label
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('label', 'vtis', 'owned_vrs', 'drops', 'base_label'))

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
                self.label,
                self.vtis,
                self.owned_vrs,
                self.drops,
                self.base_label,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            label,
            vtis,
            owned_vrs,
            drops,
            base_label,
        ):
            __dc_gen__object_setattr__(self, 'label', label)
            __dc_gen__object_setattr__(self, 'vtis', vtis)
            __dc_gen__object_setattr__(self, 'owned_vrs', owned_vrs)
            __dc_gen__object_setattr__(self, 'drops', drops)
            __dc_gen__object_setattr__(self, 'base_label', base_label)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'label',
                'vtis',
                'owned_vrs',
                'drops',
                'base_label',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"label={self.label!r}")
            if (s := __dc_gen__short_repr__(self.vtis)) is not None:
                parts.append(f"vtis={s}")
            if (s := __dc_gen__short_repr__(self.owned_vrs)) is not None:
                parts.append(f"owned_vrs={s}")
            if (s := __dc_gen__short_repr__(self.drops)) is not None:
                parts.append(f"drops={s}")
            parts.append(f"base_label={self.base_label!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3aa49642ea859f405a3fa119761d0d8ac275c282',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('state', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('chain', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('"
            "ck_frame', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ck_lp', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ck_nlp', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('made', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'missing', 'short'), (('callee_temps', True, True, None, True, False, N"
            "one, False, None), 'instance', 'factory', 'short'), (('virt_ctors', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'value', 'short'), (('has_virt', True, True, None, True, False, None, False, None"
            "), 'instance', 'value', False), (('pops', True, True, None, True, False, None, False, None), 'instance', '"
            "value', False), (('raised_label', True, True, None, True, False, None, False, None), 'instance', 'value', "
            "False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.lowering.resuming', 'ActiveCallee'),
    ),
)
def _process_dataclass__3aa49642ea859f405a3fa119761d0d8ac275c282():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__has_virt__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__pops__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__raised_label__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__virt_ctors__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__factory__callee_temps__ = __dc_gen__spec__.fields[6].default_factory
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
                    self.state == other.state and
                    self.chain == other.chain and
                    self.ck_frame == other.ck_frame and
                    self.ck_lp == other.ck_lp and
                    self.ck_nlp == other.ck_nlp and
                    self.made == other.made and
                    self.callee_temps == other.callee_temps and
                    self.virt_ctors == other.virt_ctors and
                    self.has_virt == other.has_virt and
                    self.pops == other.pops and
                    self.raised_label == other.raised_label
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            state,
            chain,
            ck_frame,
            ck_lp,
            ck_nlp,
            made,
            callee_temps=__dc_gen__HAS_DEFAULT_FACTORY__,
            virt_ctors=__dc_gen__init__default__virt_ctors__,
            has_virt=__dc_gen__init__default__has_virt__,
            pops=__dc_gen__init__default__pops__,
            raised_label=__dc_gen__init__default__raised_label__,
        ):
            self.state = state
            self.chain = chain
            self.ck_frame = ck_frame
            self.ck_lp = ck_lp
            self.ck_nlp = ck_nlp
            self.made = made
            self.callee_temps = __dc_gen__init__factory__callee_temps__() if callee_temps is __dc_gen__HAS_DEFAULT_FACTORY__ else callee_temps
            self.virt_ctors = virt_ctors
            self.has_virt = has_virt
            self.pops = pops
            self.raised_label = raised_label

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'state',
                'chain',
                'ck_frame',
                'ck_lp',
                'ck_nlp',
                'made',
                'callee_temps',
                'virt_ctors',
                'has_virt',
                'pops',
                'raised_label',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.chain)) is not None:
                parts.append(f"chain={s}")
            parts.append(f"ck_frame={self.ck_frame!r}")
            parts.append(f"ck_lp={self.ck_lp!r}")
            parts.append(f"ck_nlp={self.ck_nlp!r}")
            if (s := __dc_gen__short_repr__(self.made)) is not None:
                parts.append(f"made={s}")
            if (s := __dc_gen__short_repr__(self.callee_temps)) is not None:
                parts.append(f"callee_temps={s}")
            if (s := __dc_gen__short_repr__(self.virt_ctors)) is not None:
                parts.append(f"virt_ctors={s}")
            parts.append(f"has_virt={self.has_virt!r}")
            parts.append(f"pops={self.pops!r}")
            parts.append(f"raised_label={self.raised_label!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c5b94872f20636696a918253aa4e6b556220a82b',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('parts', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('kept_plan', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "live_inner_owned', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('de"
            "fer_close', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('defer_rel"
            "ease', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), 'short'), ((Fals"
            "e,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.fusions.tuplesplices', '_TupleSplicePlan'),
    ),
)
def _process_dataclass__c5b94872f20636696a918253aa4e6b556220a82b():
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
                    self.parts == other.parts and
                    self.kept_plan == other.kept_plan and
                    self.live_inner_owned == other.live_inner_owned and
                    self.defer_close == other.defer_close and
                    self.defer_release == other.defer_release
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            parts,
            kept_plan,
            live_inner_owned,
            defer_close,
            defer_release,
        ):
            self.parts = parts
            self.kept_plan = kept_plan
            self.live_inner_owned = live_inner_owned
            self.defer_close = defer_close
            self.defer_release = defer_release

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'parts',
                'kept_plan',
                'live_inner_owned',
                'defer_close',
                'defer_release',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.parts)) is not None:
                parts.append(f"parts={s}")
            if (s := __dc_gen__short_repr__(self.kept_plan)) is not None:
                parts.append(f"kept_plan={s}")
            if (s := __dc_gen__short_repr__(self.live_inner_owned)) is not None:
                parts.append(f"live_inner_owned={s}")
            if (s := __dc_gen__short_repr__(self.defer_close)) is not None:
                parts.append(f"defer_close={s}")
            if (s := __dc_gen__short_repr__(self.defer_release)) is not None:
                parts.append(f"defer_release={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6cd5827578d4fda57f9f6ac2f9361bdb129849e2',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('for_iters', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('arg_kill_ops', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('kill_locs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('st"
            "ate_holders', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), 'short'),"
            " ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.iters.common', 'IterUseScan'),
    ),
)
def _process_dataclass__6cd5827578d4fda57f9f6ac2f9361bdb129849e2():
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
                    self.for_iters == other.for_iters and
                    self.arg_kill_ops == other.arg_kill_ops and
                    self.kill_locs == other.kill_locs and
                    self.state_holders == other.state_holders
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            for_iters,
            arg_kill_ops,
            kill_locs,
            state_holders,
        ):
            self.for_iters = for_iters
            self.arg_kill_ops = arg_kill_ops
            self.kill_locs = kill_locs
            self.state_holders = state_holders

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'for_iters',
                'arg_kill_ops',
                'kill_locs',
                'state_holders',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.for_iters)) is not None:
                parts.append(f"for_iters={s}")
            if (s := __dc_gen__short_repr__(self.arg_kill_ops)) is not None:
                parts.append(f"arg_kill_ops={s}")
            if (s := __dc_gen__short_repr__(self.kill_locs)) is not None:
                parts.append(f"kill_locs={s}")
            if (s := __dc_gen__short_repr__(self.state_holders)) is not None:
                parts.append(f"state_holders={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='147f5ecf381a207eb2b8df0aefac466a24bb28f6',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('body', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('pair_op', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('to_"
            "del', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ti0', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('ti1', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', False)), 'short'), ((False,), (), ('set_none',), (False,"
            " False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.iters.common', 'PairUnpackPlan'),
    ),
)
def _process_dataclass__147f5ecf381a207eb2b8df0aefac466a24bb28f6():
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
                    self.body == other.body and
                    self.pair_op == other.pair_op and
                    self.to_del == other.to_del and
                    self.ti0 == other.ti0 and
                    self.ti1 == other.ti1
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            body,
            pair_op,
            to_del,
            ti0,
            ti1,
        ):
            self.body = body
            self.pair_op = pair_op
            self.to_del = to_del
            self.ti0 = ti0
            self.ti1 = ti1

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'body',
                'pair_op',
                'to_del',
                'ti0',
                'ti1',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.body)) is not None:
                parts.append(f"body={s}")
            if (s := __dc_gen__short_repr__(self.pair_op)) is not None:
                parts.append(f"pair_op={s}")
            if (s := __dc_gen__short_repr__(self.to_del)) is not None:
                parts.append(f"to_del={s}")
            if (s := __dc_gen__short_repr__(self.ti0)) is not None:
                parts.append(f"ti0={s}")
            if (s := __dc_gen__short_repr__(self.ti1)) is not None:
                parts.append(f"ti1={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e46e830a8a5d208e94ba9740afe25b972ecb9760',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('body', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('pair_op', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('to_"
            "del', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('items', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False)), 'short'), ((False,), (), ('set"
            "_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.iters.common', 'TupleUnpackPlan'),
    ),
)
def _process_dataclass__e46e830a8a5d208e94ba9740afe25b972ecb9760():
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
                    self.body == other.body and
                    self.pair_op == other.pair_op and
                    self.to_del == other.to_del and
                    self.items == other.items
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            body,
            pair_op,
            to_del,
            items,
        ):
            self.body = body
            self.pair_op = pair_op
            self.to_del = to_del
            self.items = items

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'body',
                'pair_op',
                'to_del',
                'items',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.body)) is not None:
                parts.append(f"body={s}")
            if (s := __dc_gen__short_repr__(self.pair_op)) is not None:
                parts.append(f"pair_op={s}")
            if (s := __dc_gen__short_repr__(self.to_del)) is not None:
                parts.append(f"to_del={s}")
            if (s := __dc_gen__short_repr__(self.items)) is not None:
                parts.append(f"items={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ea1f9ac0747db4b8111f69bed1bf69140a11fe89',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('block', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('op', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('kin"
            "d', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('vid', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', 'or_none'), (('val', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', 'short'), (('const_val', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', 'short'), (('strip_args', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'factory', 'short'), (('strip_arg_vids', True, True, None, True, False, None, False,"
            " None), 'instance', 'factory', 'short'), (('extra', True, True, None, True, False, None, False, None), 'in"
            "stance', 'value', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False),"
            " (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.effects', 'FoldOp'),
    ),
)
def _process_dataclass__ea1f9ac0747db4b8111f69bed1bf69140a11fe89():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__const_val__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__extra__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__val__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__vid__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__factory__strip_arg_vids__ = __dc_gen__spec__.fields[7].default_factory
        __dc_gen__init__factory__strip_args__ = __dc_gen__spec__.fields[6].default_factory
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
                    self.block == other.block and
                    self.op == other.op and
                    self.kind == other.kind and
                    self.vid == other.vid and
                    self.val == other.val and
                    self.const_val == other.const_val and
                    self.strip_args == other.strip_args and
                    self.strip_arg_vids == other.strip_arg_vids and
                    self.extra == other.extra
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            block,
            op,
            kind,
            vid=__dc_gen__init__default__vid__,
            val=__dc_gen__init__default__val__,
            const_val=__dc_gen__init__default__const_val__,
            strip_args=__dc_gen__HAS_DEFAULT_FACTORY__,
            strip_arg_vids=__dc_gen__HAS_DEFAULT_FACTORY__,
            extra=__dc_gen__init__default__extra__,
        ):
            self.block = block
            self.op = op
            self.kind = kind
            self.vid = vid
            self.val = val
            self.const_val = const_val
            self.strip_args = __dc_gen__init__factory__strip_args__() if strip_args is __dc_gen__HAS_DEFAULT_FACTORY__ else strip_args
            self.strip_arg_vids = __dc_gen__init__factory__strip_arg_vids__() if strip_arg_vids is __dc_gen__HAS_DEFAULT_FACTORY__ else strip_arg_vids
            self.extra = extra

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'block',
                'op',
                'kind',
                'vid',
                'val',
                'const_val',
                'strip_args',
                'strip_arg_vids',
                'extra',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.block)) is not None:
                parts.append(f"block={s}")
            if (s := __dc_gen__short_repr__(self.op)) is not None:
                parts.append(f"op={s}")
            parts.append(f"kind={self.kind!r}")
            if (v := self.vid) is not None:
                parts.append(f"vid={v!r}")
            if (s := __dc_gen__short_repr__(self.val)) is not None:
                parts.append(f"val={s}")
            if (s := __dc_gen__short_repr__(self.const_val)) is not None:
                parts.append(f"const_val={s}")
            if (s := __dc_gen__short_repr__(self.strip_args)) is not None:
                parts.append(f"strip_args={s}")
            if (s := __dc_gen__short_repr__(self.strip_arg_vids)) is not None:
                parts.append(f"strip_arg_vids={s}")
            if (s := __dc_gen__short_repr__(self.extra)) is not None:
                parts.append(f"extra={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d4213b2892d1c0415b7c62086ee2c6c8a4d372e5',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('vid', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('block', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('loca"
            "l_idx', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fields', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('live_flag', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('set_none'"
            ",), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.effects', 'LocalExitMat'),
    ),
)
def _process_dataclass__d4213b2892d1c0415b7c62086ee2c6c8a4d372e5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__live_flag__ = __dc_gen__spec__.fields[4].default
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
                    self.vid == other.vid and
                    self.block == other.block and
                    self.local_idx == other.local_idx and
                    self.fields == other.fields and
                    self.live_flag == other.live_flag
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            vid,
            block,
            local_idx,
            fields,
            live_flag=__dc_gen__init__default__live_flag__,
        ):
            self.vid = vid
            self.block = block
            self.local_idx = local_idx
            self.fields = fields
            self.live_flag = live_flag

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'vid',
                'block',
                'local_idx',
                'fields',
                'live_flag',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"vid={self.vid!r}")
            if (s := __dc_gen__short_repr__(self.block)) is not None:
                parts.append(f"block={s}")
            parts.append(f"local_idx={self.local_idx!r}")
            if (s := __dc_gen__short_repr__(self.fields)) is not None:
                parts.append(f"fields={s}")
            if (s := __dc_gen__short_repr__(self.live_flag)) is not None:
                parts.append(f"live_flag={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ad10aef0a139187aaff2a9c98b619fe970b08433',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('vid', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('block', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('befo"
            "re_op', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('fields', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('state', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', 'short'), (('placeholder', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', 'short'), (('into_locals', True, True, None, True,"
            " False, None, False, None), 'instance', 'value', False), (('is_edge_mat', True, True, None, True, False, N"
            "one, False, None), 'instance', 'value', False), (('edge_target', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'value', 'short'), (('mat_snap', True, True, None, True, False, None, False, None), "
            "'instance', 'value', 'short'), (('is_nested_mat', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (),"
            " (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.effects', 'MatRequest'),
    ),
)
def _process_dataclass__ad10aef0a139187aaff2a9c98b619fe970b08433():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__edge_target__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__into_locals__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__is_edge_mat__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__is_nested_mat__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__mat_snap__ = __dc_gen__spec__.fields[9].default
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
                    self.vid == other.vid and
                    self.block == other.block and
                    self.before_op == other.before_op and
                    self.fields == other.fields and
                    self.state == other.state and
                    self.placeholder == other.placeholder and
                    self.into_locals == other.into_locals and
                    self.is_edge_mat == other.is_edge_mat and
                    self.edge_target == other.edge_target and
                    self.mat_snap == other.mat_snap and
                    self.is_nested_mat == other.is_nested_mat
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            vid,
            block,
            before_op,
            fields,
            state,
            placeholder,
            into_locals=__dc_gen__init__default__into_locals__,
            is_edge_mat=__dc_gen__init__default__is_edge_mat__,
            edge_target=__dc_gen__init__default__edge_target__,
            mat_snap=__dc_gen__init__default__mat_snap__,
            is_nested_mat=__dc_gen__init__default__is_nested_mat__,
        ):
            self.vid = vid
            self.block = block
            self.before_op = before_op
            self.fields = fields
            self.state = state
            self.placeholder = placeholder
            self.into_locals = into_locals
            self.is_edge_mat = is_edge_mat
            self.edge_target = edge_target
            self.mat_snap = mat_snap
            self.is_nested_mat = is_nested_mat

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'vid',
                'block',
                'before_op',
                'fields',
                'state',
                'placeholder',
                'into_locals',
                'is_edge_mat',
                'edge_target',
                'mat_snap',
                'is_nested_mat',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"vid={self.vid!r}")
            if (s := __dc_gen__short_repr__(self.block)) is not None:
                parts.append(f"block={s}")
            if (s := __dc_gen__short_repr__(self.before_op)) is not None:
                parts.append(f"before_op={s}")
            if (s := __dc_gen__short_repr__(self.fields)) is not None:
                parts.append(f"fields={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.placeholder)) is not None:
                parts.append(f"placeholder={s}")
            parts.append(f"into_locals={self.into_locals!r}")
            parts.append(f"is_edge_mat={self.is_edge_mat!r}")
            if (s := __dc_gen__short_repr__(self.edge_target)) is not None:
                parts.append(f"edge_target={s}")
            if (s := __dc_gen__short_repr__(self.mat_snap)) is not None:
                parts.append(f"mat_snap={s}")
            parts.append(f"is_nested_mat={self.is_nested_mat!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ab7297e4d3c922d4cd33578c1cb110f2e32ac310',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('descs', True, True, None, True, False, None, False, None), 'instance', 'factory', Fa"
            "lse), (('active_vids', True, True, None, True, False, None, False, None), 'instance', 'factory', False), ("
            "('aborted_vids', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('root"
            "_aborted_vids', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('synth"
            "_phis', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('mat_requests'"
            ", True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('folds', True, True,"
            " None, True, False, None, False, None), 'instance', 'factory', False), (('snapshots', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'factory', False), (('resumed_cuts', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'factory', False), (('local_exit_mats', True, True, None, True, False"
            ", None, False, None), 'instance', 'factory', False), (('field_captures', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'factory', False), (('field_releases', True, True, None, True, False, None, "
            "False, None), 'instance', 'factory', False), (('unwrapped_boxes', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'factory', False), (('stolen_scalar_box_loads', True, True, None, True, False, None"
            ", False, None), 'instance', 'factory', False), (('op_arg_rewrites', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'factory', False), (('term_val_rewrites', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'factory', False), (('phi_inc_rewrites', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'factory', False), (('dead_ir_phis', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'factory', False), (('placeholders', True, True, None, True, False, None, False, None), 'i"
            "nstance', 'factory', False)), 'short'), ((False,), (), ('set_none',), (False, False), ((), (), False, Fals"
            "e), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.effects', 'PeaPlan'),
    ),
)
def _process_dataclass__ab7297e4d3c922d4cd33578c1cb110f2e32ac310():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__factory__aborted_vids__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__init__factory__active_vids__ = __dc_gen__spec__.fields[1].default_factory
        __dc_gen__init__factory__dead_ir_phis__ = __dc_gen__spec__.fields[17].default_factory
        __dc_gen__init__factory__descs__ = __dc_gen__spec__.fields[0].default_factory
        __dc_gen__init__factory__field_captures__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory__field_releases__ = __dc_gen__spec__.fields[11].default_factory
        __dc_gen__init__factory__folds__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__local_exit_mats__ = __dc_gen__spec__.fields[9].default_factory
        __dc_gen__init__factory__mat_requests__ = __dc_gen__spec__.fields[5].default_factory
        __dc_gen__init__factory__op_arg_rewrites__ = __dc_gen__spec__.fields[14].default_factory
        __dc_gen__init__factory__phi_inc_rewrites__ = __dc_gen__spec__.fields[16].default_factory
        __dc_gen__init__factory__placeholders__ = __dc_gen__spec__.fields[18].default_factory
        __dc_gen__init__factory__resumed_cuts__ = __dc_gen__spec__.fields[8].default_factory
        __dc_gen__init__factory__root_aborted_vids__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__snapshots__ = __dc_gen__spec__.fields[7].default_factory
        __dc_gen__init__factory__stolen_scalar_box_loads__ = __dc_gen__spec__.fields[13].default_factory
        __dc_gen__init__factory__synth_phis__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__init__factory__term_val_rewrites__ = __dc_gen__spec__.fields[15].default_factory
        __dc_gen__init__factory__unwrapped_boxes__ = __dc_gen__spec__.fields[12].default_factory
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
                    self.descs == other.descs and
                    self.active_vids == other.active_vids and
                    self.aborted_vids == other.aborted_vids and
                    self.root_aborted_vids == other.root_aborted_vids and
                    self.synth_phis == other.synth_phis and
                    self.mat_requests == other.mat_requests and
                    self.folds == other.folds and
                    self.snapshots == other.snapshots and
                    self.resumed_cuts == other.resumed_cuts and
                    self.local_exit_mats == other.local_exit_mats and
                    self.field_captures == other.field_captures and
                    self.field_releases == other.field_releases and
                    self.unwrapped_boxes == other.unwrapped_boxes and
                    self.stolen_scalar_box_loads == other.stolen_scalar_box_loads and
                    self.op_arg_rewrites == other.op_arg_rewrites and
                    self.term_val_rewrites == other.term_val_rewrites and
                    self.phi_inc_rewrites == other.phi_inc_rewrites and
                    self.dead_ir_phis == other.dead_ir_phis and
                    self.placeholders == other.placeholders
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            descs=__dc_gen__HAS_DEFAULT_FACTORY__,
            active_vids=__dc_gen__HAS_DEFAULT_FACTORY__,
            aborted_vids=__dc_gen__HAS_DEFAULT_FACTORY__,
            root_aborted_vids=__dc_gen__HAS_DEFAULT_FACTORY__,
            synth_phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            mat_requests=__dc_gen__HAS_DEFAULT_FACTORY__,
            folds=__dc_gen__HAS_DEFAULT_FACTORY__,
            snapshots=__dc_gen__HAS_DEFAULT_FACTORY__,
            resumed_cuts=__dc_gen__HAS_DEFAULT_FACTORY__,
            local_exit_mats=__dc_gen__HAS_DEFAULT_FACTORY__,
            field_captures=__dc_gen__HAS_DEFAULT_FACTORY__,
            field_releases=__dc_gen__HAS_DEFAULT_FACTORY__,
            unwrapped_boxes=__dc_gen__HAS_DEFAULT_FACTORY__,
            stolen_scalar_box_loads=__dc_gen__HAS_DEFAULT_FACTORY__,
            op_arg_rewrites=__dc_gen__HAS_DEFAULT_FACTORY__,
            term_val_rewrites=__dc_gen__HAS_DEFAULT_FACTORY__,
            phi_inc_rewrites=__dc_gen__HAS_DEFAULT_FACTORY__,
            dead_ir_phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            placeholders=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.descs = __dc_gen__init__factory__descs__() if descs is __dc_gen__HAS_DEFAULT_FACTORY__ else descs
            self.active_vids = __dc_gen__init__factory__active_vids__() if active_vids is __dc_gen__HAS_DEFAULT_FACTORY__ else active_vids
            self.aborted_vids = __dc_gen__init__factory__aborted_vids__() if aborted_vids is __dc_gen__HAS_DEFAULT_FACTORY__ else aborted_vids
            self.root_aborted_vids = __dc_gen__init__factory__root_aborted_vids__() if root_aborted_vids is __dc_gen__HAS_DEFAULT_FACTORY__ else root_aborted_vids
            self.synth_phis = __dc_gen__init__factory__synth_phis__() if synth_phis is __dc_gen__HAS_DEFAULT_FACTORY__ else synth_phis
            self.mat_requests = __dc_gen__init__factory__mat_requests__() if mat_requests is __dc_gen__HAS_DEFAULT_FACTORY__ else mat_requests
            self.folds = __dc_gen__init__factory__folds__() if folds is __dc_gen__HAS_DEFAULT_FACTORY__ else folds
            self.snapshots = __dc_gen__init__factory__snapshots__() if snapshots is __dc_gen__HAS_DEFAULT_FACTORY__ else snapshots
            self.resumed_cuts = __dc_gen__init__factory__resumed_cuts__() if resumed_cuts is __dc_gen__HAS_DEFAULT_FACTORY__ else resumed_cuts
            self.local_exit_mats = __dc_gen__init__factory__local_exit_mats__() if local_exit_mats is __dc_gen__HAS_DEFAULT_FACTORY__ else local_exit_mats
            self.field_captures = __dc_gen__init__factory__field_captures__() if field_captures is __dc_gen__HAS_DEFAULT_FACTORY__ else field_captures
            self.field_releases = __dc_gen__init__factory__field_releases__() if field_releases is __dc_gen__HAS_DEFAULT_FACTORY__ else field_releases
            self.unwrapped_boxes = __dc_gen__init__factory__unwrapped_boxes__() if unwrapped_boxes is __dc_gen__HAS_DEFAULT_FACTORY__ else unwrapped_boxes
            self.stolen_scalar_box_loads = __dc_gen__init__factory__stolen_scalar_box_loads__() if stolen_scalar_box_loads is __dc_gen__HAS_DEFAULT_FACTORY__ else stolen_scalar_box_loads
            self.op_arg_rewrites = __dc_gen__init__factory__op_arg_rewrites__() if op_arg_rewrites is __dc_gen__HAS_DEFAULT_FACTORY__ else op_arg_rewrites
            self.term_val_rewrites = __dc_gen__init__factory__term_val_rewrites__() if term_val_rewrites is __dc_gen__HAS_DEFAULT_FACTORY__ else term_val_rewrites
            self.phi_inc_rewrites = __dc_gen__init__factory__phi_inc_rewrites__() if phi_inc_rewrites is __dc_gen__HAS_DEFAULT_FACTORY__ else phi_inc_rewrites
            self.dead_ir_phis = __dc_gen__init__factory__dead_ir_phis__() if dead_ir_phis is __dc_gen__HAS_DEFAULT_FACTORY__ else dead_ir_phis
            self.placeholders = __dc_gen__init__factory__placeholders__() if placeholders is __dc_gen__HAS_DEFAULT_FACTORY__ else placeholders

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'descs',
                'active_vids',
                'aborted_vids',
                'root_aborted_vids',
                'synth_phis',
                'mat_requests',
                'folds',
                'snapshots',
                'resumed_cuts',
                'local_exit_mats',
                'field_captures',
                'field_releases',
                'unwrapped_boxes',
                'stolen_scalar_box_loads',
                'op_arg_rewrites',
                'term_val_rewrites',
                'phi_inc_rewrites',
                'dead_ir_phis',
                'placeholders',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.descs)) is not None:
                parts.append(f"descs={s}")
            if (s := __dc_gen__short_repr__(self.active_vids)) is not None:
                parts.append(f"active_vids={s}")
            if (s := __dc_gen__short_repr__(self.aborted_vids)) is not None:
                parts.append(f"aborted_vids={s}")
            if (s := __dc_gen__short_repr__(self.root_aborted_vids)) is not None:
                parts.append(f"root_aborted_vids={s}")
            if (s := __dc_gen__short_repr__(self.synth_phis)) is not None:
                parts.append(f"synth_phis={s}")
            if (s := __dc_gen__short_repr__(self.mat_requests)) is not None:
                parts.append(f"mat_requests={s}")
            if (s := __dc_gen__short_repr__(self.folds)) is not None:
                parts.append(f"folds={s}")
            if (s := __dc_gen__short_repr__(self.snapshots)) is not None:
                parts.append(f"snapshots={s}")
            if (s := __dc_gen__short_repr__(self.resumed_cuts)) is not None:
                parts.append(f"resumed_cuts={s}")
            if (s := __dc_gen__short_repr__(self.local_exit_mats)) is not None:
                parts.append(f"local_exit_mats={s}")
            if (s := __dc_gen__short_repr__(self.field_captures)) is not None:
                parts.append(f"field_captures={s}")
            if (s := __dc_gen__short_repr__(self.field_releases)) is not None:
                parts.append(f"field_releases={s}")
            if (s := __dc_gen__short_repr__(self.unwrapped_boxes)) is not None:
                parts.append(f"unwrapped_boxes={s}")
            if (s := __dc_gen__short_repr__(self.stolen_scalar_box_loads)) is not None:
                parts.append(f"stolen_scalar_box_loads={s}")
            if (s := __dc_gen__short_repr__(self.op_arg_rewrites)) is not None:
                parts.append(f"op_arg_rewrites={s}")
            if (s := __dc_gen__short_repr__(self.term_val_rewrites)) is not None:
                parts.append(f"term_val_rewrites={s}")
            if (s := __dc_gen__short_repr__(self.phi_inc_rewrites)) is not None:
                parts.append(f"phi_inc_rewrites={s}")
            if (s := __dc_gen__short_repr__(self.dead_ir_phis)) is not None:
                parts.append(f"dead_ir_phis={s}")
            if (s := __dc_gen__short_repr__(self.placeholders)) is not None:
                parts.append(f"placeholders={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='683fb3089f8a66231f8f9f95897828caebd5faf4',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('vid', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('mode', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('b_join'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('hot_idx', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False), (('p_cold', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'missing', 'short'), (('join_phi', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'missing', 'short'), (('cut_idx', True, True, None, True, False, None,"
            " False, None), 'instance', 'missing', False), (('leave_op', True, True, None, True, False, None, False, No"
            "ne), 'instance', 'value', 'short'), (('prefix_ops', True, True, None, True, False, None, False, None), 'in"
            "stance', 'value', 'short'), (('extra', True, True, None, True, False, None, False, None), 'instance', 'val"
            "ue', 'short'), (('vids', True, True, None, True, False, None, False, None), 'instance', 'value', False)), "
            "False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.effects', 'ResumedCut'),
    ),
)
def _process_dataclass__683fb3089f8a66231f8f9f95897828caebd5faf4():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__extra__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__leave_op__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__prefix_ops__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__vids__ = __dc_gen__spec__.fields[10].default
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
                    self.vid == other.vid and
                    self.mode == other.mode and
                    self.b_join == other.b_join and
                    self.hot_idx == other.hot_idx and
                    self.p_cold == other.p_cold and
                    self.join_phi == other.join_phi and
                    self.cut_idx == other.cut_idx and
                    self.leave_op == other.leave_op and
                    self.prefix_ops == other.prefix_ops and
                    self.extra == other.extra and
                    self.vids == other.vids
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            vid,
            mode,
            b_join,
            hot_idx,
            p_cold,
            join_phi,
            cut_idx,
            leave_op=__dc_gen__init__default__leave_op__,
            prefix_ops=__dc_gen__init__default__prefix_ops__,
            extra=__dc_gen__init__default__extra__,
            vids=__dc_gen__init__default__vids__,
        ):
            self.vid = vid
            self.mode = mode
            self.b_join = b_join
            self.hot_idx = hot_idx
            self.p_cold = p_cold
            self.join_phi = join_phi
            self.cut_idx = cut_idx
            self.leave_op = leave_op
            self.prefix_ops = prefix_ops
            self.extra = extra
            self.vids = vids

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'vid',
                'mode',
                'b_join',
                'hot_idx',
                'p_cold',
                'join_phi',
                'cut_idx',
                'leave_op',
                'prefix_ops',
                'extra',
                'vids',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"vid={self.vid!r}")
            parts.append(f"mode={self.mode!r}")
            if (s := __dc_gen__short_repr__(self.b_join)) is not None:
                parts.append(f"b_join={s}")
            parts.append(f"hot_idx={self.hot_idx!r}")
            if (s := __dc_gen__short_repr__(self.p_cold)) is not None:
                parts.append(f"p_cold={s}")
            if (s := __dc_gen__short_repr__(self.join_phi)) is not None:
                parts.append(f"join_phi={s}")
            parts.append(f"cut_idx={self.cut_idx!r}")
            if (s := __dc_gen__short_repr__(self.leave_op)) is not None:
                parts.append(f"leave_op={s}")
            if (s := __dc_gen__short_repr__(self.prefix_ops)) is not None:
                parts.append(f"prefix_ops={s}")
            if (s := __dc_gen__short_repr__(self.extra)) is not None:
                parts.append(f"extra={s}")
            parts.append(f"vids={self.vids!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4345a60ce4d557f30ba9625796ac339ec8c4dd08',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('block', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('op', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('value_s"
            "naps', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('pending_locals"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('nullable_snaps', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'factory', False), (('nested_fields', True, "
            "True, None, True, False, None, False, None), 'instance', 'factory', False), (('escaped_val_repl', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'factory', False), (('escaped_val_vids', True, True"
            ", None, True, False, None, False, None), 'instance', 'factory', False), (('rewind_state', True, True, None"
            ", True, False, None, False, None), 'instance', 'value', False), (('extra_drops', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'factory', False), (('strip_drops', True, True, None, True, False, N"
            "one, False, None), 'instance', 'factory', False), (('strip_drop_vids', True, True, None, True, False, None"
            ", False, None), 'instance', 'factory', False)), 'short'), ((False,), (), ('set_none',), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.effects', 'SnapshotReq'),
    ),
)
def _process_dataclass__4345a60ce4d557f30ba9625796ac339ec8c4dd08():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__rewind_state__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__factory__escaped_val_repl__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__escaped_val_vids__ = __dc_gen__spec__.fields[7].default_factory
        __dc_gen__init__factory__extra_drops__ = __dc_gen__spec__.fields[9].default_factory
        __dc_gen__init__factory__nested_fields__ = __dc_gen__spec__.fields[5].default_factory
        __dc_gen__init__factory__nullable_snaps__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__init__factory__strip_drop_vids__ = __dc_gen__spec__.fields[11].default_factory
        __dc_gen__init__factory__strip_drops__ = __dc_gen__spec__.fields[10].default_factory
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
                    self.block == other.block and
                    self.op == other.op and
                    self.value_snaps == other.value_snaps and
                    self.pending_locals == other.pending_locals and
                    self.nullable_snaps == other.nullable_snaps and
                    self.nested_fields == other.nested_fields and
                    self.escaped_val_repl == other.escaped_val_repl and
                    self.escaped_val_vids == other.escaped_val_vids and
                    self.rewind_state == other.rewind_state and
                    self.extra_drops == other.extra_drops and
                    self.strip_drops == other.strip_drops and
                    self.strip_drop_vids == other.strip_drop_vids
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            block,
            op,
            value_snaps,
            pending_locals,
            nullable_snaps=__dc_gen__HAS_DEFAULT_FACTORY__,
            nested_fields=__dc_gen__HAS_DEFAULT_FACTORY__,
            escaped_val_repl=__dc_gen__HAS_DEFAULT_FACTORY__,
            escaped_val_vids=__dc_gen__HAS_DEFAULT_FACTORY__,
            rewind_state=__dc_gen__init__default__rewind_state__,
            extra_drops=__dc_gen__HAS_DEFAULT_FACTORY__,
            strip_drops=__dc_gen__HAS_DEFAULT_FACTORY__,
            strip_drop_vids=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.block = block
            self.op = op
            self.value_snaps = value_snaps
            self.pending_locals = pending_locals
            self.nullable_snaps = __dc_gen__init__factory__nullable_snaps__() if nullable_snaps is __dc_gen__HAS_DEFAULT_FACTORY__ else nullable_snaps
            self.nested_fields = __dc_gen__init__factory__nested_fields__() if nested_fields is __dc_gen__HAS_DEFAULT_FACTORY__ else nested_fields
            self.escaped_val_repl = __dc_gen__init__factory__escaped_val_repl__() if escaped_val_repl is __dc_gen__HAS_DEFAULT_FACTORY__ else escaped_val_repl
            self.escaped_val_vids = __dc_gen__init__factory__escaped_val_vids__() if escaped_val_vids is __dc_gen__HAS_DEFAULT_FACTORY__ else escaped_val_vids
            self.rewind_state = rewind_state
            self.extra_drops = __dc_gen__init__factory__extra_drops__() if extra_drops is __dc_gen__HAS_DEFAULT_FACTORY__ else extra_drops
            self.strip_drops = __dc_gen__init__factory__strip_drops__() if strip_drops is __dc_gen__HAS_DEFAULT_FACTORY__ else strip_drops
            self.strip_drop_vids = __dc_gen__init__factory__strip_drop_vids__() if strip_drop_vids is __dc_gen__HAS_DEFAULT_FACTORY__ else strip_drop_vids

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'block',
                'op',
                'value_snaps',
                'pending_locals',
                'nullable_snaps',
                'nested_fields',
                'escaped_val_repl',
                'escaped_val_vids',
                'rewind_state',
                'extra_drops',
                'strip_drops',
                'strip_drop_vids',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.block)) is not None:
                parts.append(f"block={s}")
            if (s := __dc_gen__short_repr__(self.op)) is not None:
                parts.append(f"op={s}")
            if (s := __dc_gen__short_repr__(self.value_snaps)) is not None:
                parts.append(f"value_snaps={s}")
            if (s := __dc_gen__short_repr__(self.pending_locals)) is not None:
                parts.append(f"pending_locals={s}")
            if (s := __dc_gen__short_repr__(self.nullable_snaps)) is not None:
                parts.append(f"nullable_snaps={s}")
            if (s := __dc_gen__short_repr__(self.nested_fields)) is not None:
                parts.append(f"nested_fields={s}")
            if (s := __dc_gen__short_repr__(self.escaped_val_repl)) is not None:
                parts.append(f"escaped_val_repl={s}")
            if (s := __dc_gen__short_repr__(self.escaped_val_vids)) is not None:
                parts.append(f"escaped_val_vids={s}")
            if (s := __dc_gen__short_repr__(self.rewind_state)) is not None:
                parts.append(f"rewind_state={s}")
            if (s := __dc_gen__short_repr__(self.extra_drops)) is not None:
                parts.append(f"extra_drops={s}")
            if (s := __dc_gen__short_repr__(self.strip_drops)) is not None:
                parts.append(f"strip_drops={s}")
            if (s := __dc_gen__short_repr__(self.strip_drop_vids)) is not None:
                parts.append(f"strip_drop_vids={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='16b663e14cb91b37018327b0a27c9e18c1377c42',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('block', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('rep', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('type"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', 'or_none'), (('incoming', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('placeholder', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('vid', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', 'or_none'), (('is_loop_phi', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'value', False), (('resolved', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'value', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), ()"
            ", False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.effects', 'SyntheticPhi'),
    ),
)
def _process_dataclass__16b663e14cb91b37018327b0a27c9e18c1377c42():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__is_loop_phi__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__resolved__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__vid__ = __dc_gen__spec__.fields[5].default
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
                    self.block == other.block and
                    self.rep == other.rep and
                    self.type == other.type and
                    self.incoming == other.incoming and
                    self.placeholder == other.placeholder and
                    self.vid == other.vid and
                    self.is_loop_phi == other.is_loop_phi and
                    self.resolved == other.resolved
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            block,
            rep,
            type,
            incoming,
            placeholder,
            vid=__dc_gen__init__default__vid__,
            is_loop_phi=__dc_gen__init__default__is_loop_phi__,
            resolved=__dc_gen__init__default__resolved__,
        ):
            self.block = block
            self.rep = rep
            self.type = type
            self.incoming = incoming
            self.placeholder = placeholder
            self.vid = vid
            self.is_loop_phi = is_loop_phi
            self.resolved = resolved

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'block',
                'rep',
                'type',
                'incoming',
                'placeholder',
                'vid',
                'is_loop_phi',
                'resolved',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.block)) is not None:
                parts.append(f"block={s}")
            parts.append(f"rep={self.rep!r}")
            if (v := self.type) is not None:
                parts.append(f"type={v!r}")
            if (s := __dc_gen__short_repr__(self.incoming)) is not None:
                parts.append(f"incoming={s}")
            if (s := __dc_gen__short_repr__(self.placeholder)) is not None:
                parts.append(f"placeholder={s}")
            if (v := self.vid) is not None:
                parts.append(f"vid={v!r}")
            parts.append(f"is_loop_phi={self.is_loop_phi!r}")
            if (s := __dc_gen__short_repr__(self.resolved)) is not None:
                parts.append(f"resolved={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0318271fe62dc4c0ea56736e8fda2d4835fae035',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('state', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('field_phis', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')"
            ", (('local_phis', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('l"
            "ive_phis', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('phi_phis"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('opt_phis', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ('s"
            "et_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.loopanalysis', '_HeaderPhis'),
    ),
)
def _process_dataclass__0318271fe62dc4c0ea56736e8fda2d4835fae035():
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
                    self.state == other.state and
                    self.field_phis == other.field_phis and
                    self.local_phis == other.local_phis and
                    self.live_phis == other.live_phis and
                    self.phi_phis == other.phi_phis and
                    self.opt_phis == other.opt_phis
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            state,
            field_phis,
            local_phis,
            live_phis,
            phi_phis,
            opt_phis,
        ):
            self.state = state
            self.field_phis = field_phis
            self.local_phis = local_phis
            self.live_phis = live_phis
            self.phi_phis = phi_phis
            self.opt_phis = opt_phis

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'state',
                'field_phis',
                'local_phis',
                'live_phis',
                'phi_phis',
                'opt_phis',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.field_phis)) is not None:
                parts.append(f"field_phis={s}")
            if (s := __dc_gen__short_repr__(self.local_phis)) is not None:
                parts.append(f"local_phis={s}")
            if (s := __dc_gen__short_repr__(self.live_phis)) is not None:
                parts.append(f"live_phis={s}")
            if (s := __dc_gen__short_repr__(self.phi_phis)) is not None:
                parts.append(f"phi_phis={s}")
            if (s := __dc_gen__short_repr__(self.opt_phis)) is not None:
                parts.append(f"opt_phis={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4c75c1a28285bfef85d60da539fdef8d6f09fc91',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('alloc_op', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('al"
            "loc_block', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('type_ve"
            "rsion', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('instr', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ('a"
            "dd',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.model', 'AllocDesc'),
    ),
)
def _process_dataclass__4c75c1a28285bfef85d60da539fdef8d6f09fc91():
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
                    self.cls == other.cls and
                    self.alloc_op == other.alloc_op and
                    self.alloc_block == other.alloc_block and
                    self.type_version == other.type_version and
                    self.instr == other.instr
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'alloc_op', 'alloc_block', 'type_version', 'instr'))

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
                self.alloc_op,
                self.alloc_block,
                self.type_version,
                self.instr,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            alloc_op,
            alloc_block,
            type_version,
            instr,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'alloc_op', alloc_op)
            __dc_gen__object_setattr__(self, 'alloc_block', alloc_block)
            __dc_gen__object_setattr__(self, 'type_version', type_version)
            __dc_gen__object_setattr__(self, 'instr', instr)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'alloc_op',
                'alloc_block',
                'type_version',
                'instr',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"cls={self.cls!r}")
            if (s := __dc_gen__short_repr__(self.alloc_op)) is not None:
                parts.append(f"alloc_op={s}")
            if (s := __dc_gen__short_repr__(self.alloc_block)) is not None:
                parts.append(f"alloc_block={s}")
            parts.append(f"type_version={self.type_version!r}")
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
    installer_sha1='2123c1e0c64a4d1b7c764bb5dcefe4737c6eb8ac',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('alloc_op', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('al"
            "loc_block', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('init_si"
            "ze', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,),"
            " (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.model', 'DictDesc'),
        ('paal.hir.passes.escape.pea.model', 'ListDesc'),
    ),
)
def _process_dataclass__2123c1e0c64a4d1b7c764bb5dcefe4737c6eb8ac():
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
                    self.cls == other.cls and
                    self.alloc_op == other.alloc_op and
                    self.alloc_block == other.alloc_block and
                    self.init_size == other.init_size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'alloc_op', 'alloc_block', 'init_size'))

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
                self.alloc_op,
                self.alloc_block,
                self.init_size,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            alloc_op,
            alloc_block,
            init_size,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'alloc_op', alloc_op)
            __dc_gen__object_setattr__(self, 'alloc_block', alloc_block)
            __dc_gen__object_setattr__(self, 'init_size', init_size)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'alloc_op',
                'alloc_block',
                'init_size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"cls={self.cls!r}")
            if (s := __dc_gen__short_repr__(self.alloc_op)) is not None:
                parts.append(f"alloc_op={s}")
            if (s := __dc_gen__short_repr__(self.alloc_block)) is not None:
                parts.append(f"alloc_block={s}")
            parts.append(f"init_size={self.init_size!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f8e28badc6842d3ae46d43562236aac68688768a',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('val', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('vid', True, True, None, True, False, None, False, None), 'instance', 'value', 'or_none'), (('owne"
            "d', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('needs_dup', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'value', False), (('stolen_from_alloc', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False), (('boxed_from', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', 'short'), (('meta', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('set_none',), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.model', 'FieldSlot'),
    ),
)
def _process_dataclass__f8e28badc6842d3ae46d43562236aac68688768a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__boxed_from__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__meta__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__needs_dup__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__owned__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__stolen_from_alloc__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__vid__ = __dc_gen__spec__.fields[1].default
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
                    self.val == other.val and
                    self.vid == other.vid and
                    self.owned == other.owned and
                    self.needs_dup == other.needs_dup and
                    self.stolen_from_alloc == other.stolen_from_alloc and
                    self.boxed_from == other.boxed_from and
                    self.meta == other.meta
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            val,
            vid=__dc_gen__init__default__vid__,
            owned=__dc_gen__init__default__owned__,
            needs_dup=__dc_gen__init__default__needs_dup__,
            stolen_from_alloc=__dc_gen__init__default__stolen_from_alloc__,
            boxed_from=__dc_gen__init__default__boxed_from__,
            meta=__dc_gen__init__default__meta__,
        ):
            self.val = val
            self.vid = vid
            self.owned = owned
            self.needs_dup = needs_dup
            self.stolen_from_alloc = stolen_from_alloc
            self.boxed_from = boxed_from
            self.meta = meta

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'val',
                'vid',
                'owned',
                'needs_dup',
                'stolen_from_alloc',
                'boxed_from',
                'meta',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.val)) is not None:
                parts.append(f"val={s}")
            if (v := self.vid) is not None:
                parts.append(f"vid={v!r}")
            parts.append(f"owned={self.owned!r}")
            parts.append(f"needs_dup={self.needs_dup!r}")
            parts.append(f"stolen_from_alloc={self.stolen_from_alloc!r}")
            if (s := __dc_gen__short_repr__(self.boxed_from)) is not None:
                parts.append(f"boxed_from={s}")
            if (s := __dc_gen__short_repr__(self.meta)) is not None:
                parts.append(f"meta={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4c916f605f321d68eff2d61735ed72cf891b45aa',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('vid', True, True, None, True, False, None, False, None), 'instance', 'value', 'or_no"
            "ne'), (('nullable', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('l"
            "ive_flag', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('store_op',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', 'short')), False), ((False,), (),"
            " ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.model', 'LocalBinding'),
    ),
)
def _process_dataclass__4c916f605f321d68eff2d61735ed72cf891b45aa():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__live_flag__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__nullable__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__store_op__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__vid__ = __dc_gen__spec__.fields[0].default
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
                    self.vid == other.vid and
                    self.nullable == other.nullable and
                    self.live_flag == other.live_flag and
                    self.store_op == other.store_op
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            vid=__dc_gen__init__default__vid__,
            nullable=__dc_gen__init__default__nullable__,
            live_flag=__dc_gen__init__default__live_flag__,
            store_op=__dc_gen__init__default__store_op__,
        ):
            self.vid = vid
            self.nullable = nullable
            self.live_flag = live_flag
            self.store_op = store_op

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'vid',
                'nullable',
                'live_flag',
                'store_op',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (v := self.vid) is not None:
                parts.append(f"vid={v!r}")
            if (s := __dc_gen__short_repr__(self.nullable)) is not None:
                parts.append(f"nullable={s}")
            if (s := __dc_gen__short_repr__(self.live_flag)) is not None:
                parts.append(f"live_flag={s}")
            if (s := __dc_gen__short_repr__(self.store_op)) is not None:
                parts.append(f"store_op={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cf58d3bb34397bb26a87bb8afefa5fc6222bed1e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('is_none', True, True, None, True, False, None, False, None), 'instance', 'missing', '"
            "short'), (('vid', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('non"
            "e_val', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('merge_block"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,),"
            " (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.model', 'NullableEntry'),
    ),
)
def _process_dataclass__cf58d3bb34397bb26a87bb8afefa5fc6222bed1e():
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
                    self.is_none == other.is_none and
                    self.vid == other.vid and
                    self.none_val == other.none_val and
                    self.merge_block == other.merge_block
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('is_none', 'vid', 'none_val', 'merge_block'))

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
                self.is_none,
                self.vid,
                self.none_val,
                self.merge_block,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            is_none,
            vid,
            none_val,
            merge_block,
        ):
            __dc_gen__object_setattr__(self, 'is_none', is_none)
            __dc_gen__object_setattr__(self, 'vid', vid)
            __dc_gen__object_setattr__(self, 'none_val', none_val)
            __dc_gen__object_setattr__(self, 'merge_block', merge_block)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'is_none',
                'vid',
                'none_val',
                'merge_block',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.is_none)) is not None:
                parts.append(f"is_none={s}")
            parts.append(f"vid={self.vid!r}")
            if (s := __dc_gen__short_repr__(self.none_val)) is not None:
                parts.append(f"none_val={s}")
            if (s := __dc_gen__short_repr__(self.merge_block)) is not None:
                parts.append(f"merge_block={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9582d95933f5df63557aff2a7f8aaaab98ae4351',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('vid', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('desc', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('kind'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fields', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', 'short'), (('mat_val', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'value', 'short'), (('merge_block', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'value', 'short'), (('edge_states', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', 'short'), (('init_rewind_clean', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'value', False), (('pre_init_vids', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'factory', 'short'), (('clobbered', True, True, None, True, False, None, False, None"
            "), 'instance', 'value', False), (('live_refs', True, True, None, True, False, None, False, None), 'instanc"
            "e', 'factory', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), ()"
            ", (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.model', 'ObjState'),
    ),
)
def _process_dataclass__9582d95933f5df63557aff2a7f8aaaab98ae4351():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__clobbered__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__edge_states__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__init_rewind_clean__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__mat_val__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__merge_block__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__factory__live_refs__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory__pre_init_vids__ = __dc_gen__spec__.fields[8].default_factory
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
                    self.vid == other.vid and
                    self.desc == other.desc and
                    self.kind == other.kind and
                    self.fields == other.fields and
                    self.mat_val == other.mat_val and
                    self.merge_block == other.merge_block and
                    self.edge_states == other.edge_states and
                    self.init_rewind_clean == other.init_rewind_clean and
                    self.pre_init_vids == other.pre_init_vids and
                    self.clobbered == other.clobbered and
                    self.live_refs == other.live_refs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            vid,
            desc,
            kind,
            fields,
            mat_val=__dc_gen__init__default__mat_val__,
            merge_block=__dc_gen__init__default__merge_block__,
            edge_states=__dc_gen__init__default__edge_states__,
            init_rewind_clean=__dc_gen__init__default__init_rewind_clean__,
            pre_init_vids=__dc_gen__HAS_DEFAULT_FACTORY__,
            clobbered=__dc_gen__init__default__clobbered__,
            live_refs=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.vid = vid
            self.desc = desc
            self.kind = kind
            self.fields = fields
            self.mat_val = mat_val
            self.merge_block = merge_block
            self.edge_states = edge_states
            self.init_rewind_clean = init_rewind_clean
            self.pre_init_vids = __dc_gen__init__factory__pre_init_vids__() if pre_init_vids is __dc_gen__HAS_DEFAULT_FACTORY__ else pre_init_vids
            self.clobbered = clobbered
            self.live_refs = __dc_gen__init__factory__live_refs__() if live_refs is __dc_gen__HAS_DEFAULT_FACTORY__ else live_refs

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'vid',
                'desc',
                'kind',
                'fields',
                'mat_val',
                'merge_block',
                'edge_states',
                'init_rewind_clean',
                'pre_init_vids',
                'clobbered',
                'live_refs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"vid={self.vid!r}")
            if (s := __dc_gen__short_repr__(self.desc)) is not None:
                parts.append(f"desc={s}")
            parts.append(f"kind={self.kind!r}")
            if (s := __dc_gen__short_repr__(self.fields)) is not None:
                parts.append(f"fields={s}")
            if (s := __dc_gen__short_repr__(self.mat_val)) is not None:
                parts.append(f"mat_val={s}")
            if (s := __dc_gen__short_repr__(self.merge_block)) is not None:
                parts.append(f"merge_block={s}")
            if (s := __dc_gen__short_repr__(self.edge_states)) is not None:
                parts.append(f"edge_states={s}")
            parts.append(f"init_rewind_clean={self.init_rewind_clean!r}")
            if (s := __dc_gen__short_repr__(self.pre_init_vids)) is not None:
                parts.append(f"pre_init_vids={s}")
            parts.append(f"clobbered={self.clobbered!r}")
            if (s := __dc_gen__short_repr__(self.live_refs)) is not None:
                parts.append(f"live_refs={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d345f1d746f66a93b2dd6dd00eb983ff372861b5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('alloc_op', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('al"
            "loc_block', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ("
            "(False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.model', 'ObjectDesc'),
    ),
)
def _process_dataclass__d345f1d746f66a93b2dd6dd00eb983ff372861b5():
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
                    self.cls == other.cls and
                    self.alloc_op == other.alloc_op and
                    self.alloc_block == other.alloc_block
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'alloc_op', 'alloc_block'))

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
                self.alloc_op,
                self.alloc_block,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            alloc_op,
            alloc_block,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'alloc_op', alloc_op)
            __dc_gen__object_setattr__(self, 'alloc_block', alloc_block)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'alloc_op',
                'alloc_block',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"cls={self.cls!r}")
            if (s := __dc_gen__short_repr__(self.alloc_op)) is not None:
                parts.append(f"alloc_op={s}")
            if (s := __dc_gen__short_repr__(self.alloc_block)) is not None:
                parts.append(f"alloc_block={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8b08cdc9322241521bc03ba75797cf742eae7cd5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('alloc_op', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('al"
            "loc_block', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('ctor', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('cls_val', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('null_val', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', 'short'), (('init_fn', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'missing', 'short'), (('init_ver', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'missing', False), (('cell_obj', True, True, None, True, False, None, False, "
            "None), 'instance', 'missing', 'short'), (('cell_want', True, True, None, True, False, None, False, None), "
            "'instance', 'missing', 'short'), (('offset_to_idx', True, True, None, True, False, None, False, None), 'in"
            "stance', 'missing', 'short'), (('nfields', True, True, None, True, False, None, False, None), 'instance', "
            "'missing', False), (('from_call', True, True, None, True, False, None, False, None), 'instance', 'value', "
            "False), (('out_placeholders', True, True, None, True, False, None, False, None), 'instance', 'value', 'sho"
            "rt')), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (N"
            "one,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.model', 'RecordDesc'),
    ),
)
def _process_dataclass__8b08cdc9322241521bc03ba75797cf742eae7cd5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__from_call__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__out_placeholders__ = __dc_gen__spec__.fields[13].default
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
                    self.cls == other.cls and
                    self.alloc_op == other.alloc_op and
                    self.alloc_block == other.alloc_block and
                    self.ctor == other.ctor and
                    self.cls_val == other.cls_val and
                    self.null_val == other.null_val and
                    self.init_fn == other.init_fn and
                    self.init_ver == other.init_ver and
                    self.cell_obj == other.cell_obj and
                    self.cell_want == other.cell_want and
                    self.offset_to_idx == other.offset_to_idx and
                    self.nfields == other.nfields and
                    self.from_call == other.from_call and
                    self.out_placeholders == other.out_placeholders
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'alloc_op', 'alloc_block', 'ctor', 'cls_val', 'null_val', 'init_fn', 'init_ver', 'cell_obj', 'cell_want', 'offset_to_idx', 'nfields', 'from_call', 'out_placeholders'))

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
                self.alloc_op,
                self.alloc_block,
                self.ctor,
                self.cls_val,
                self.null_val,
                self.init_fn,
                self.init_ver,
                self.cell_obj,
                self.cell_want,
                self.offset_to_idx,
                self.nfields,
                self.from_call,
                self.out_placeholders,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            alloc_op,
            alloc_block,
            ctor,
            cls_val,
            null_val,
            init_fn,
            init_ver,
            cell_obj,
            cell_want,
            offset_to_idx,
            nfields,
            from_call=__dc_gen__init__default__from_call__,
            out_placeholders=__dc_gen__init__default__out_placeholders__,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'alloc_op', alloc_op)
            __dc_gen__object_setattr__(self, 'alloc_block', alloc_block)
            __dc_gen__object_setattr__(self, 'ctor', ctor)
            __dc_gen__object_setattr__(self, 'cls_val', cls_val)
            __dc_gen__object_setattr__(self, 'null_val', null_val)
            __dc_gen__object_setattr__(self, 'init_fn', init_fn)
            __dc_gen__object_setattr__(self, 'init_ver', init_ver)
            __dc_gen__object_setattr__(self, 'cell_obj', cell_obj)
            __dc_gen__object_setattr__(self, 'cell_want', cell_want)
            __dc_gen__object_setattr__(self, 'offset_to_idx', offset_to_idx)
            __dc_gen__object_setattr__(self, 'nfields', nfields)
            __dc_gen__object_setattr__(self, 'from_call', from_call)
            __dc_gen__object_setattr__(self, 'out_placeholders', out_placeholders)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'alloc_op',
                'alloc_block',
                'ctor',
                'cls_val',
                'null_val',
                'init_fn',
                'init_ver',
                'cell_obj',
                'cell_want',
                'offset_to_idx',
                'nfields',
                'from_call',
                'out_placeholders',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"cls={self.cls!r}")
            if (s := __dc_gen__short_repr__(self.alloc_op)) is not None:
                parts.append(f"alloc_op={s}")
            if (s := __dc_gen__short_repr__(self.alloc_block)) is not None:
                parts.append(f"alloc_block={s}")
            if (s := __dc_gen__short_repr__(self.ctor)) is not None:
                parts.append(f"ctor={s}")
            if (s := __dc_gen__short_repr__(self.cls_val)) is not None:
                parts.append(f"cls_val={s}")
            if (s := __dc_gen__short_repr__(self.null_val)) is not None:
                parts.append(f"null_val={s}")
            if (s := __dc_gen__short_repr__(self.init_fn)) is not None:
                parts.append(f"init_fn={s}")
            parts.append(f"init_ver={self.init_ver!r}")
            if (s := __dc_gen__short_repr__(self.cell_obj)) is not None:
                parts.append(f"cell_obj={s}")
            if (s := __dc_gen__short_repr__(self.cell_want)) is not None:
                parts.append(f"cell_want={s}")
            if (s := __dc_gen__short_repr__(self.offset_to_idx)) is not None:
                parts.append(f"offset_to_idx={s}")
            parts.append(f"nfields={self.nfields!r}")
            parts.append(f"from_call={self.from_call!r}")
            if (s := __dc_gen__short_repr__(self.out_placeholders)) is not None:
                parts.append(f"out_placeholders={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1505e0a6dbbf4f5e3a70283b788ec00f63df2af7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('alloc_op', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('al"
            "loc_block', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('size', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('from_call', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'value', False), (('out_placeholders', True, True, N"
            "one, True, False, None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('add',), (Fa"
            "lse, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.model', 'TupleDesc'),
    ),
)
def _process_dataclass__1505e0a6dbbf4f5e3a70283b788ec00f63df2af7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__from_call__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__out_placeholders__ = __dc_gen__spec__.fields[5].default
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
                    self.cls == other.cls and
                    self.alloc_op == other.alloc_op and
                    self.alloc_block == other.alloc_block and
                    self.size == other.size and
                    self.from_call == other.from_call and
                    self.out_placeholders == other.out_placeholders
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'alloc_op', 'alloc_block', 'size', 'from_call', 'out_placeholders'))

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
                self.alloc_op,
                self.alloc_block,
                self.size,
                self.from_call,
                self.out_placeholders,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            alloc_op,
            alloc_block,
            size,
            from_call=__dc_gen__init__default__from_call__,
            out_placeholders=__dc_gen__init__default__out_placeholders__,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'alloc_op', alloc_op)
            __dc_gen__object_setattr__(self, 'alloc_block', alloc_block)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'from_call', from_call)
            __dc_gen__object_setattr__(self, 'out_placeholders', out_placeholders)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'alloc_op',
                'alloc_block',
                'size',
                'from_call',
                'out_placeholders',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"cls={self.cls!r}")
            if (s := __dc_gen__short_repr__(self.alloc_op)) is not None:
                parts.append(f"alloc_op={s}")
            if (s := __dc_gen__short_repr__(self.alloc_block)) is not None:
                parts.append(f"alloc_block={s}")
            parts.append(f"size={self.size!r}")
            parts.append(f"from_call={self.from_call!r}")
            if (s := __dc_gen__short_repr__(self.out_placeholders)) is not None:
                parts.append(f"out_placeholders={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='028b3f6f40365a2e81cb89b2551724a1e62c2cac',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('objects', True, True, None, True, False, None, False, None), 'instance', 'factory', "
            "False), (('aliases', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('"
            "nullables', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('locals_',"
            " True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('slot_has_real', True"
            ", True, None, True, False, None, False, None), 'instance', 'factory', False), (('unboxed_loads', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'factory', False), (('folded_vals', True, True, None"
            ", True, False, None, False, None), 'instance', 'factory', False), (('read_origin', True, True, None, True,"
            " False, None, False, None), 'instance', 'factory', False), (('null_markers', True, True, None, True, False"
            ", None, False, None), 'instance', 'factory', False), (('pending_unpack', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', False)), 'short'), ((False,), (), ('set_none',), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.model', 'VirtualState'),
    ),
)
def _process_dataclass__028b3f6f40365a2e81cb89b2551724a1e62c2cac():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__pending_unpack__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__factory__aliases__ = __dc_gen__spec__.fields[1].default_factory
        __dc_gen__init__factory__folded_vals__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__locals___ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__null_markers__ = __dc_gen__spec__.fields[8].default_factory
        __dc_gen__init__factory__nullables__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__init__factory__objects__ = __dc_gen__spec__.fields[0].default_factory
        __dc_gen__init__factory__read_origin__ = __dc_gen__spec__.fields[7].default_factory
        __dc_gen__init__factory__slot_has_real__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__init__factory__unboxed_loads__ = __dc_gen__spec__.fields[5].default_factory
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
                    self.objects == other.objects and
                    self.aliases == other.aliases and
                    self.nullables == other.nullables and
                    self.locals_ == other.locals_ and
                    self.slot_has_real == other.slot_has_real and
                    self.unboxed_loads == other.unboxed_loads and
                    self.folded_vals == other.folded_vals and
                    self.read_origin == other.read_origin and
                    self.null_markers == other.null_markers and
                    self.pending_unpack == other.pending_unpack
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            objects=__dc_gen__HAS_DEFAULT_FACTORY__,
            aliases=__dc_gen__HAS_DEFAULT_FACTORY__,
            nullables=__dc_gen__HAS_DEFAULT_FACTORY__,
            locals_=__dc_gen__HAS_DEFAULT_FACTORY__,
            slot_has_real=__dc_gen__HAS_DEFAULT_FACTORY__,
            unboxed_loads=__dc_gen__HAS_DEFAULT_FACTORY__,
            folded_vals=__dc_gen__HAS_DEFAULT_FACTORY__,
            read_origin=__dc_gen__HAS_DEFAULT_FACTORY__,
            null_markers=__dc_gen__HAS_DEFAULT_FACTORY__,
            pending_unpack=__dc_gen__init__default__pending_unpack__,
        ):
            self.objects = __dc_gen__init__factory__objects__() if objects is __dc_gen__HAS_DEFAULT_FACTORY__ else objects
            self.aliases = __dc_gen__init__factory__aliases__() if aliases is __dc_gen__HAS_DEFAULT_FACTORY__ else aliases
            self.nullables = __dc_gen__init__factory__nullables__() if nullables is __dc_gen__HAS_DEFAULT_FACTORY__ else nullables
            self.locals_ = __dc_gen__init__factory__locals___() if locals_ is __dc_gen__HAS_DEFAULT_FACTORY__ else locals_
            self.slot_has_real = __dc_gen__init__factory__slot_has_real__() if slot_has_real is __dc_gen__HAS_DEFAULT_FACTORY__ else slot_has_real
            self.unboxed_loads = __dc_gen__init__factory__unboxed_loads__() if unboxed_loads is __dc_gen__HAS_DEFAULT_FACTORY__ else unboxed_loads
            self.folded_vals = __dc_gen__init__factory__folded_vals__() if folded_vals is __dc_gen__HAS_DEFAULT_FACTORY__ else folded_vals
            self.read_origin = __dc_gen__init__factory__read_origin__() if read_origin is __dc_gen__HAS_DEFAULT_FACTORY__ else read_origin
            self.null_markers = __dc_gen__init__factory__null_markers__() if null_markers is __dc_gen__HAS_DEFAULT_FACTORY__ else null_markers
            self.pending_unpack = pending_unpack

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'objects',
                'aliases',
                'nullables',
                'locals_',
                'slot_has_real',
                'unboxed_loads',
                'folded_vals',
                'read_origin',
                'null_markers',
                'pending_unpack',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.objects)) is not None:
                parts.append(f"objects={s}")
            if (s := __dc_gen__short_repr__(self.aliases)) is not None:
                parts.append(f"aliases={s}")
            if (s := __dc_gen__short_repr__(self.nullables)) is not None:
                parts.append(f"nullables={s}")
            if (s := __dc_gen__short_repr__(self.locals_)) is not None:
                parts.append(f"locals_={s}")
            if (s := __dc_gen__short_repr__(self.slot_has_real)) is not None:
                parts.append(f"slot_has_real={s}")
            if (s := __dc_gen__short_repr__(self.unboxed_loads)) is not None:
                parts.append(f"unboxed_loads={s}")
            if (s := __dc_gen__short_repr__(self.folded_vals)) is not None:
                parts.append(f"folded_vals={s}")
            if (s := __dc_gen__short_repr__(self.read_origin)) is not None:
                parts.append(f"read_origin={s}")
            if (s := __dc_gen__short_repr__(self.null_markers)) is not None:
                parts.append(f"null_markers={s}")
            if (s := __dc_gen__short_repr__(self.pending_unpack)) is not None:
                parts.append(f"pending_unpack={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fe3ca324797ce529c6eb02f2e9bf7572e89d1ad8',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('header', True, True, None, True, False, None, False, None), 'instance', 'missing', '"
            "short'), (('body', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('"
            "entry_preds', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('back_"
            "preds', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('forced_esca"
            "pe_vids', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('forced_es"
            "cape_locals', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('refin"
            "ed_reps', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('rebound_l"
            "ocals', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('rebound_phi"
            "s', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('forced_escape_p"
            "his', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('real_slots', "
            "True, True, None, True, False, None, False, None), 'instance', 'factory', 'short')), False), ((False,), ()"
            ", ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.vtable', 'LoopMeta'),
    ),
)
def _process_dataclass__fe3ca324797ce529c6eb02f2e9bf7572e89d1ad8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__factory__forced_escape_locals__ = __dc_gen__spec__.fields[5].default_factory
        __dc_gen__init__factory__forced_escape_phis__ = __dc_gen__spec__.fields[9].default_factory
        __dc_gen__init__factory__forced_escape_vids__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__init__factory__real_slots__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory__rebound_locals__ = __dc_gen__spec__.fields[7].default_factory
        __dc_gen__init__factory__rebound_phis__ = __dc_gen__spec__.fields[8].default_factory
        __dc_gen__init__factory__refined_reps__ = __dc_gen__spec__.fields[6].default_factory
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
                    self.header == other.header and
                    self.body == other.body and
                    self.entry_preds == other.entry_preds and
                    self.back_preds == other.back_preds and
                    self.forced_escape_vids == other.forced_escape_vids and
                    self.forced_escape_locals == other.forced_escape_locals and
                    self.refined_reps == other.refined_reps and
                    self.rebound_locals == other.rebound_locals and
                    self.rebound_phis == other.rebound_phis and
                    self.forced_escape_phis == other.forced_escape_phis and
                    self.real_slots == other.real_slots
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            header,
            body,
            entry_preds,
            back_preds,
            forced_escape_vids=__dc_gen__HAS_DEFAULT_FACTORY__,
            forced_escape_locals=__dc_gen__HAS_DEFAULT_FACTORY__,
            refined_reps=__dc_gen__HAS_DEFAULT_FACTORY__,
            rebound_locals=__dc_gen__HAS_DEFAULT_FACTORY__,
            rebound_phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            forced_escape_phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            real_slots=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.header = header
            self.body = body
            self.entry_preds = entry_preds
            self.back_preds = back_preds
            self.forced_escape_vids = __dc_gen__init__factory__forced_escape_vids__() if forced_escape_vids is __dc_gen__HAS_DEFAULT_FACTORY__ else forced_escape_vids
            self.forced_escape_locals = __dc_gen__init__factory__forced_escape_locals__() if forced_escape_locals is __dc_gen__HAS_DEFAULT_FACTORY__ else forced_escape_locals
            self.refined_reps = __dc_gen__init__factory__refined_reps__() if refined_reps is __dc_gen__HAS_DEFAULT_FACTORY__ else refined_reps
            self.rebound_locals = __dc_gen__init__factory__rebound_locals__() if rebound_locals is __dc_gen__HAS_DEFAULT_FACTORY__ else rebound_locals
            self.rebound_phis = __dc_gen__init__factory__rebound_phis__() if rebound_phis is __dc_gen__HAS_DEFAULT_FACTORY__ else rebound_phis
            self.forced_escape_phis = __dc_gen__init__factory__forced_escape_phis__() if forced_escape_phis is __dc_gen__HAS_DEFAULT_FACTORY__ else forced_escape_phis
            self.real_slots = __dc_gen__init__factory__real_slots__() if real_slots is __dc_gen__HAS_DEFAULT_FACTORY__ else real_slots

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'header',
                'body',
                'entry_preds',
                'back_preds',
                'forced_escape_vids',
                'forced_escape_locals',
                'refined_reps',
                'rebound_locals',
                'rebound_phis',
                'forced_escape_phis',
                'real_slots',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.header)) is not None:
                parts.append(f"header={s}")
            if (s := __dc_gen__short_repr__(self.body)) is not None:
                parts.append(f"body={s}")
            if (s := __dc_gen__short_repr__(self.entry_preds)) is not None:
                parts.append(f"entry_preds={s}")
            if (s := __dc_gen__short_repr__(self.back_preds)) is not None:
                parts.append(f"back_preds={s}")
            if (s := __dc_gen__short_repr__(self.forced_escape_vids)) is not None:
                parts.append(f"forced_escape_vids={s}")
            if (s := __dc_gen__short_repr__(self.forced_escape_locals)) is not None:
                parts.append(f"forced_escape_locals={s}")
            if (s := __dc_gen__short_repr__(self.refined_reps)) is not None:
                parts.append(f"refined_reps={s}")
            if (s := __dc_gen__short_repr__(self.rebound_locals)) is not None:
                parts.append(f"rebound_locals={s}")
            if (s := __dc_gen__short_repr__(self.rebound_phis)) is not None:
                parts.append(f"rebound_phis={s}")
            if (s := __dc_gen__short_repr__(self.forced_escape_phis)) is not None:
                parts.append(f"forced_escape_phis={s}")
            if (s := __dc_gen__short_repr__(self.real_slots)) is not None:
                parts.append(f"real_slots={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f5bd8bbfdddc986cce2dac42c90969dcde4bffca',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('max_rounds', True, True, None, True, False, None, False, None), 'instance', 'value', "
            "False), (('max_loop_iters', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ", (('max_candidates', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fal"
            "se), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.escape.pea.vtable', 'PeaConfig'),
    ),
)
def _process_dataclass__f5bd8bbfdddc986cce2dac42c90969dcde4bffca():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__max_candidates__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__max_loop_iters__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__max_rounds__ = __dc_gen__spec__.fields[0].default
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
                    self.max_rounds == other.max_rounds and
                    self.max_loop_iters == other.max_loop_iters and
                    self.max_candidates == other.max_candidates
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('max_rounds', 'max_loop_iters', 'max_candidates'))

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
                self.max_rounds,
                self.max_loop_iters,
                self.max_candidates,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            max_rounds=__dc_gen__init__default__max_rounds__,
            max_loop_iters=__dc_gen__init__default__max_loop_iters__,
            max_candidates=__dc_gen__init__default__max_candidates__,
        ):
            __dc_gen__object_setattr__(self, 'max_rounds', max_rounds)
            __dc_gen__object_setattr__(self, 'max_loop_iters', max_loop_iters)
            __dc_gen__object_setattr__(self, 'max_candidates', max_candidates)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'max_rounds',
                'max_loop_iters',
                'max_candidates',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"max_rounds={self.max_rounds!r}, "
                f"max_loop_iters={self.max_loop_iters!r}, "
                f"max_candidates={self.max_candidates!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4e42fdc12c94ea88942468cd5545c5170ceaabc3',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('graph', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('seen_is', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), ("
            "('seen_imm_cls', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('se"
            "en_unbox', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('seen_non"
            "null', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('repl', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('added_is', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', 'short'), (('added_imm', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', 'short'), (('added_unbox', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'missing', 'short'), (('added_nn', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'missing', 'short'), (('kept', True, True, None, True, False, None, False, N"
            "one), 'instance', 'missing', 'short'), (('changed', True, True, None, True, False, None, False, None), 'in"
            "stance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), ("
            "), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.guardrules', 'ImmGuardCtx'),
    ),
)
def _process_dataclass__4e42fdc12c94ea88942468cd5545c5170ceaabc3():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__changed__ = __dc_gen__spec__.fields[11].default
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
                    self.graph == other.graph and
                    self.seen_is == other.seen_is and
                    self.seen_imm_cls == other.seen_imm_cls and
                    self.seen_unbox == other.seen_unbox and
                    self.seen_nonnull == other.seen_nonnull and
                    self.repl == other.repl and
                    self.added_is == other.added_is and
                    self.added_imm == other.added_imm and
                    self.added_unbox == other.added_unbox and
                    self.added_nn == other.added_nn and
                    self.kept == other.kept and
                    self.changed == other.changed
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            graph,
            seen_is,
            seen_imm_cls,
            seen_unbox,
            seen_nonnull,
            repl,
            added_is,
            added_imm,
            added_unbox,
            added_nn,
            kept,
            changed=__dc_gen__init__default__changed__,
        ):
            self.graph = graph
            self.seen_is = seen_is
            self.seen_imm_cls = seen_imm_cls
            self.seen_unbox = seen_unbox
            self.seen_nonnull = seen_nonnull
            self.repl = repl
            self.added_is = added_is
            self.added_imm = added_imm
            self.added_unbox = added_unbox
            self.added_nn = added_nn
            self.kept = kept
            self.changed = changed

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'graph',
                'seen_is',
                'seen_imm_cls',
                'seen_unbox',
                'seen_nonnull',
                'repl',
                'added_is',
                'added_imm',
                'added_unbox',
                'added_nn',
                'kept',
                'changed',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.graph)) is not None:
                parts.append(f"graph={s}")
            if (s := __dc_gen__short_repr__(self.seen_is)) is not None:
                parts.append(f"seen_is={s}")
            if (s := __dc_gen__short_repr__(self.seen_imm_cls)) is not None:
                parts.append(f"seen_imm_cls={s}")
            if (s := __dc_gen__short_repr__(self.seen_unbox)) is not None:
                parts.append(f"seen_unbox={s}")
            if (s := __dc_gen__short_repr__(self.seen_nonnull)) is not None:
                parts.append(f"seen_nonnull={s}")
            if (s := __dc_gen__short_repr__(self.repl)) is not None:
                parts.append(f"repl={s}")
            if (s := __dc_gen__short_repr__(self.added_is)) is not None:
                parts.append(f"added_is={s}")
            if (s := __dc_gen__short_repr__(self.added_imm)) is not None:
                parts.append(f"added_imm={s}")
            if (s := __dc_gen__short_repr__(self.added_unbox)) is not None:
                parts.append(f"added_unbox={s}")
            if (s := __dc_gen__short_repr__(self.added_nn)) is not None:
                parts.append(f"added_nn={s}")
            if (s := __dc_gen__short_repr__(self.kept)) is not None:
                parts.append(f"kept={s}")
            parts.append(f"changed={self.changed!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='225a5dfd1ab6d1614d32c14fa80a70c43c72202e',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('base_slot', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('slot_of_key', True, True, None, True, False, None, False, None), 'instance', 'missing', 'shor"
            "t'), (('slot_entry_by_slot', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('cached_field_offs', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('direct_cands', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short"
            "'), (('field_cands', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), ("
            "('planned_slot', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('de"
            "l_ops', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('strip_rel_t"
            "ail', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('strip_drop_va"
            "ls', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,"
            "), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.hoisting.acache', '_AcachePlan'),
    ),
)
def _process_dataclass__225a5dfd1ab6d1614d32c14fa80a70c43c72202e():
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
                    self.base_slot == other.base_slot and
                    self.slot_of_key == other.slot_of_key and
                    self.slot_entry_by_slot == other.slot_entry_by_slot and
                    self.cached_field_offs == other.cached_field_offs and
                    self.direct_cands == other.direct_cands and
                    self.field_cands == other.field_cands and
                    self.planned_slot == other.planned_slot and
                    self.del_ops == other.del_ops and
                    self.strip_rel_tail == other.strip_rel_tail and
                    self.strip_drop_vals == other.strip_drop_vals
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            base_slot,
            slot_of_key,
            slot_entry_by_slot,
            cached_field_offs,
            direct_cands,
            field_cands,
            planned_slot,
            del_ops,
            strip_rel_tail,
            strip_drop_vals,
        ):
            self.base_slot = base_slot
            self.slot_of_key = slot_of_key
            self.slot_entry_by_slot = slot_entry_by_slot
            self.cached_field_offs = cached_field_offs
            self.direct_cands = direct_cands
            self.field_cands = field_cands
            self.planned_slot = planned_slot
            self.del_ops = del_ops
            self.strip_rel_tail = strip_rel_tail
            self.strip_drop_vals = strip_drop_vals

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'base_slot',
                'slot_of_key',
                'slot_entry_by_slot',
                'cached_field_offs',
                'direct_cands',
                'field_cands',
                'planned_slot',
                'del_ops',
                'strip_rel_tail',
                'strip_drop_vals',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"base_slot={self.base_slot!r}")
            if (s := __dc_gen__short_repr__(self.slot_of_key)) is not None:
                parts.append(f"slot_of_key={s}")
            if (s := __dc_gen__short_repr__(self.slot_entry_by_slot)) is not None:
                parts.append(f"slot_entry_by_slot={s}")
            if (s := __dc_gen__short_repr__(self.cached_field_offs)) is not None:
                parts.append(f"cached_field_offs={s}")
            if (s := __dc_gen__short_repr__(self.direct_cands)) is not None:
                parts.append(f"direct_cands={s}")
            if (s := __dc_gen__short_repr__(self.field_cands)) is not None:
                parts.append(f"field_cands={s}")
            if (s := __dc_gen__short_repr__(self.planned_slot)) is not None:
                parts.append(f"planned_slot={s}")
            if (s := __dc_gen__short_repr__(self.del_ops)) is not None:
                parts.append(f"del_ops={s}")
            if (s := __dc_gen__short_repr__(self.strip_rel_tail)) is not None:
                parts.append(f"strip_rel_tail={s}")
            if (s := __dc_gen__short_repr__(self.strip_drop_vals)) is not None:
                parts.append(f"strip_drop_vals={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1854c2d02f60aa0f7d995e5f0226f2fe66969a27',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('non_null', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('imm_types', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('tuple_lens', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('guarde"
            "d_types', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('guarded_vse"
            "ts', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), 'short'), ((False,"
            "), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.hoisting.factrules', 'EntryFacts'),
    ),
)
def _process_dataclass__1854c2d02f60aa0f7d995e5f0226f2fe66969a27():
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
                    self.non_null == other.non_null and
                    self.imm_types == other.imm_types and
                    self.tuple_lens == other.tuple_lens and
                    self.guarded_types == other.guarded_types and
                    self.guarded_vsets == other.guarded_vsets
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('non_null', 'imm_types', 'tuple_lens', 'guarded_types', 'guarded_vsets'))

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
                self.non_null,
                self.imm_types,
                self.tuple_lens,
                self.guarded_types,
                self.guarded_vsets,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            non_null,
            imm_types,
            tuple_lens,
            guarded_types,
            guarded_vsets,
        ):
            __dc_gen__object_setattr__(self, 'non_null', non_null)
            __dc_gen__object_setattr__(self, 'imm_types', imm_types)
            __dc_gen__object_setattr__(self, 'tuple_lens', tuple_lens)
            __dc_gen__object_setattr__(self, 'guarded_types', guarded_types)
            __dc_gen__object_setattr__(self, 'guarded_vsets', guarded_vsets)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'non_null',
                'imm_types',
                'tuple_lens',
                'guarded_types',
                'guarded_vsets',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.non_null)) is not None:
                parts.append(f"non_null={s}")
            if (s := __dc_gen__short_repr__(self.imm_types)) is not None:
                parts.append(f"imm_types={s}")
            if (s := __dc_gen__short_repr__(self.tuple_lens)) is not None:
                parts.append(f"tuple_lens={s}")
            if (s := __dc_gen__short_repr__(self.guarded_types)) is not None:
                parts.append(f"guarded_types={s}")
            if (s := __dc_gen__short_repr__(self.guarded_vsets)) is not None:
                parts.append(f"guarded_vsets={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5271f66f8f019051daf23e1e1426f41298b1024d',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, True, True, False, False, None, False, False, False, False"
            ", False, False), ((('entry', True, True, None, True, True, None, False, None), 'instance', 'missing', Fals"
            "e), (('made', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('cur_blk'"
            ", True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('used_nc_hoist', True"
            ", True, None, True, True, None, False, None), 'instance', 'value', False), (('changed', True, True, None, "
            "True, True, None, False, None), 'instance', 'value', False), (('repl', True, True, None, True, True, None,"
            " False, None), 'instance', 'factory', False), (('skip_ops', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'factory', False), (('skipped_guard_types', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'factory', False), (('hoisted_ref_fields', True, True, None, True, True, None, False, None"
            "), 'instance', 'factory', False), (('cond_array_refs', True, True, None, True, True, None, False, None), '"
            "instance', 'factory', False), (('next_lock_slot', True, True, None, True, True, None, False, None), 'insta"
            "nce', 'value', False), (('obj_locks', True, True, None, True, True, None, False, None), 'instance', 'facto"
            "ry', False), (('cur_idx', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('doms_all_be', True, True, None, True, True, None, False, None), 'instance', 'value', False)), 'short'), "
            "((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.hoisting.loopstate', 'HoistAccumulator'),
    ),
)
def _process_dataclass__5271f66f8f019051daf23e1e1426f41298b1024d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__changed__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__cur_idx__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__doms_all_be__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__next_lock_slot__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__used_nc_hoist__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__factory__cond_array_refs__ = __dc_gen__spec__.fields[9].default_factory
        __dc_gen__init__factory__hoisted_ref_fields__ = __dc_gen__spec__.fields[8].default_factory
        __dc_gen__init__factory__obj_locks__ = __dc_gen__spec__.fields[11].default_factory
        __dc_gen__init__factory__repl__ = __dc_gen__spec__.fields[5].default_factory
        __dc_gen__init__factory__skip_ops__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__skipped_guard_types__ = __dc_gen__spec__.fields[7].default_factory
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
                    self.entry == other.entry and
                    self.made == other.made and
                    self.cur_blk == other.cur_blk and
                    self.used_nc_hoist == other.used_nc_hoist and
                    self.changed == other.changed and
                    self.repl == other.repl and
                    self.skip_ops == other.skip_ops and
                    self.skipped_guard_types == other.skipped_guard_types and
                    self.hoisted_ref_fields == other.hoisted_ref_fields and
                    self.cond_array_refs == other.cond_array_refs and
                    self.next_lock_slot == other.next_lock_slot and
                    self.obj_locks == other.obj_locks and
                    self.cur_idx == other.cur_idx and
                    self.doms_all_be == other.doms_all_be
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            *,
            entry,
            made,
            cur_blk,
            used_nc_hoist=__dc_gen__init__default__used_nc_hoist__,
            changed=__dc_gen__init__default__changed__,
            repl=__dc_gen__HAS_DEFAULT_FACTORY__,
            skip_ops=__dc_gen__HAS_DEFAULT_FACTORY__,
            skipped_guard_types=__dc_gen__HAS_DEFAULT_FACTORY__,
            hoisted_ref_fields=__dc_gen__HAS_DEFAULT_FACTORY__,
            cond_array_refs=__dc_gen__HAS_DEFAULT_FACTORY__,
            next_lock_slot=__dc_gen__init__default__next_lock_slot__,
            obj_locks=__dc_gen__HAS_DEFAULT_FACTORY__,
            cur_idx=__dc_gen__init__default__cur_idx__,
            doms_all_be=__dc_gen__init__default__doms_all_be__,
        ):
            self.entry = entry
            self.made = made
            self.cur_blk = cur_blk
            self.used_nc_hoist = used_nc_hoist
            self.changed = changed
            self.repl = __dc_gen__init__factory__repl__() if repl is __dc_gen__HAS_DEFAULT_FACTORY__ else repl
            self.skip_ops = __dc_gen__init__factory__skip_ops__() if skip_ops is __dc_gen__HAS_DEFAULT_FACTORY__ else skip_ops
            self.skipped_guard_types = __dc_gen__init__factory__skipped_guard_types__() if skipped_guard_types is __dc_gen__HAS_DEFAULT_FACTORY__ else skipped_guard_types
            self.hoisted_ref_fields = __dc_gen__init__factory__hoisted_ref_fields__() if hoisted_ref_fields is __dc_gen__HAS_DEFAULT_FACTORY__ else hoisted_ref_fields
            self.cond_array_refs = __dc_gen__init__factory__cond_array_refs__() if cond_array_refs is __dc_gen__HAS_DEFAULT_FACTORY__ else cond_array_refs
            self.next_lock_slot = next_lock_slot
            self.obj_locks = __dc_gen__init__factory__obj_locks__() if obj_locks is __dc_gen__HAS_DEFAULT_FACTORY__ else obj_locks
            self.cur_idx = cur_idx
            self.doms_all_be = doms_all_be

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'entry',
                'made',
                'cur_blk',
                'used_nc_hoist',
                'changed',
                'repl',
                'skip_ops',
                'skipped_guard_types',
                'hoisted_ref_fields',
                'cond_array_refs',
                'next_lock_slot',
                'obj_locks',
                'cur_idx',
                'doms_all_be',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.entry)) is not None:
                parts.append(f"entry={s}")
            if (s := __dc_gen__short_repr__(self.made)) is not None:
                parts.append(f"made={s}")
            if (s := __dc_gen__short_repr__(self.cur_blk)) is not None:
                parts.append(f"cur_blk={s}")
            if (s := __dc_gen__short_repr__(self.used_nc_hoist)) is not None:
                parts.append(f"used_nc_hoist={s}")
            if (s := __dc_gen__short_repr__(self.changed)) is not None:
                parts.append(f"changed={s}")
            if (s := __dc_gen__short_repr__(self.repl)) is not None:
                parts.append(f"repl={s}")
            if (s := __dc_gen__short_repr__(self.skip_ops)) is not None:
                parts.append(f"skip_ops={s}")
            if (s := __dc_gen__short_repr__(self.skipped_guard_types)) is not None:
                parts.append(f"skipped_guard_types={s}")
            if (s := __dc_gen__short_repr__(self.hoisted_ref_fields)) is not None:
                parts.append(f"hoisted_ref_fields={s}")
            if (s := __dc_gen__short_repr__(self.cond_array_refs)) is not None:
                parts.append(f"cond_array_refs={s}")
            if (s := __dc_gen__short_repr__(self.next_lock_slot)) is not None:
                parts.append(f"next_lock_slot={s}")
            if (s := __dc_gen__short_repr__(self.obj_locks)) is not None:
                parts.append(f"obj_locks={s}")
            if (s := __dc_gen__short_repr__(self.cur_idx)) is not None:
                parts.append(f"cur_idx={s}")
            if (s := __dc_gen__short_repr__(self.doms_all_be)) is not None:
                parts.append(f"doms_all_be={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b93863a4facaf1643eeb004de78da5cd3891bb92',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, True, True, False, False, None, False, False, False, False"
            ", False, False), ((('non_null', True, True, None, True, True, None, False, None), 'instance', 'missing', F"
            "alse), (('imm_types', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('"
            "tuple_lens', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('guarded_t"
            "ypes', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('guarded_vsets',"
            " True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('cond_gt_cands', True,"
            " True, None, True, True, None, False, None), 'instance', 'missing', False), (('pre_field_lens', True, True"
            ", None, True, True, None, False, None), 'instance', 'missing', False)), 'short'), ((False,), (), ('set_non"
            "e',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.hoisting.loopstate', 'LoopEntryFacts'),
    ),
)
def _process_dataclass__b93863a4facaf1643eeb004de78da5cd3891bb92():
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
                    self.non_null == other.non_null and
                    self.imm_types == other.imm_types and
                    self.tuple_lens == other.tuple_lens and
                    self.guarded_types == other.guarded_types and
                    self.guarded_vsets == other.guarded_vsets and
                    self.cond_gt_cands == other.cond_gt_cands and
                    self.pre_field_lens == other.pre_field_lens
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            *,
            non_null,
            imm_types,
            tuple_lens,
            guarded_types,
            guarded_vsets,
            cond_gt_cands,
            pre_field_lens,
        ):
            self.non_null = non_null
            self.imm_types = imm_types
            self.tuple_lens = tuple_lens
            self.guarded_types = guarded_types
            self.guarded_vsets = guarded_vsets
            self.cond_gt_cands = cond_gt_cands
            self.pre_field_lens = pre_field_lens

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'non_null',
                'imm_types',
                'tuple_lens',
                'guarded_types',
                'guarded_vsets',
                'cond_gt_cands',
                'pre_field_lens',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.non_null)) is not None:
                parts.append(f"non_null={s}")
            if (s := __dc_gen__short_repr__(self.imm_types)) is not None:
                parts.append(f"imm_types={s}")
            if (s := __dc_gen__short_repr__(self.tuple_lens)) is not None:
                parts.append(f"tuple_lens={s}")
            if (s := __dc_gen__short_repr__(self.guarded_types)) is not None:
                parts.append(f"guarded_types={s}")
            if (s := __dc_gen__short_repr__(self.guarded_vsets)) is not None:
                parts.append(f"guarded_vsets={s}")
            if (s := __dc_gen__short_repr__(self.cond_gt_cands)) is not None:
                parts.append(f"cond_gt_cands={s}")
            if (s := __dc_gen__short_repr__(self.pre_field_lens)) is not None:
                parts.append(f"pre_field_lens={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c72c0e143ef758eb786c62fb43de6ecc131191cb',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('graph', True, True, None, True, True, None, False, None), 'instance', 'missing', False"
            "), (('order', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('idom', T"
            "rue, True, None, True, True, None, False, None), 'instance', 'missing', False), (('where', True, True, Non"
            "e, True, True, None, False, None), 'instance', 'missing', False), (('body', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', False), (('pre', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'missing', False), (('back_edge_blks', True, True, None, True, True, None, False, None), '"
            "instance', 'missing', False), (('is_for_iter_loop', True, True, None, True, True, None, False, None), 'ins"
            "tance', 'missing', False), (('exits_ok', True, True, None, True, True, None, False, None), 'instance', 'mi"
            "ssing', False)), 'short'), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), "
            "(False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.hoisting.loopstate', 'LoopGeometry'),
    ),
)
def _process_dataclass__c72c0e143ef758eb786c62fb43de6ecc131191cb():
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
                    self.graph == other.graph and
                    self.order == other.order and
                    self.idom == other.idom and
                    self.where == other.where and
                    self.body == other.body and
                    self.pre == other.pre and
                    self.back_edge_blks == other.back_edge_blks and
                    self.is_for_iter_loop == other.is_for_iter_loop and
                    self.exits_ok == other.exits_ok
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('graph', 'order', 'idom', 'where', 'body', 'pre', 'back_edge_blks', 'is_for_iter_loop', 'exits_ok'))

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
                self.graph,
                self.order,
                self.idom,
                self.where,
                self.body,
                self.pre,
                self.back_edge_blks,
                self.is_for_iter_loop,
                self.exits_ok,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            graph,
            order,
            idom,
            where,
            body,
            pre,
            back_edge_blks,
            is_for_iter_loop,
            exits_ok,
        ):
            __dc_gen__object_setattr__(self, 'graph', graph)
            __dc_gen__object_setattr__(self, 'order', order)
            __dc_gen__object_setattr__(self, 'idom', idom)
            __dc_gen__object_setattr__(self, 'where', where)
            __dc_gen__object_setattr__(self, 'body', body)
            __dc_gen__object_setattr__(self, 'pre', pre)
            __dc_gen__object_setattr__(self, 'back_edge_blks', back_edge_blks)
            __dc_gen__object_setattr__(self, 'is_for_iter_loop', is_for_iter_loop)
            __dc_gen__object_setattr__(self, 'exits_ok', exits_ok)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'graph',
                'order',
                'idom',
                'where',
                'body',
                'pre',
                'back_edge_blks',
                'is_for_iter_loop',
                'exits_ok',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.graph)) is not None:
                parts.append(f"graph={s}")
            if (s := __dc_gen__short_repr__(self.order)) is not None:
                parts.append(f"order={s}")
            if (s := __dc_gen__short_repr__(self.idom)) is not None:
                parts.append(f"idom={s}")
            if (s := __dc_gen__short_repr__(self.where)) is not None:
                parts.append(f"where={s}")
            if (s := __dc_gen__short_repr__(self.body)) is not None:
                parts.append(f"body={s}")
            if (s := __dc_gen__short_repr__(self.pre)) is not None:
                parts.append(f"pre={s}")
            if (s := __dc_gen__short_repr__(self.back_edge_blks)) is not None:
                parts.append(f"back_edge_blks={s}")
            if (s := __dc_gen__short_repr__(self.is_for_iter_loop)) is not None:
                parts.append(f"is_for_iter_loop={s}")
            if (s := __dc_gen__short_repr__(self.exits_ok)) is not None:
                parts.append(f"exits_ok={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2e3e3f58972cb4e7ea98400878b33c1db7fb6bf5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('nc_ok', True, True, None, True, True, None, False, None), 'instance', 'missing', False"
            "), (('heap_hoist_ok', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('"
            "frame_safe_ok', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('has_de"
            "lete_field', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('stored_of"
            "fsets', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('stored_member_"
            "ranges', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('has_dict_mut'"
            ", True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('has_list_mut', True,"
            " True, None, True, True, None, False, None), 'instance', 'missing', False), (('has_set_mut', True, True, N"
            "one, True, True, None, False, None), 'instance', 'missing', False), (('has_array_mut', True, True, None, T"
            "rue, True, None, False, None), 'instance', 'missing', False), (('has_call_c', True, True, None, True, True"
            ", None, False, None), 'instance', 'missing', False), (('killed_in_loop', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'missing', False), (('obj_lock_ok', True, True, None, True, True, None, False"
            ", None), 'instance', 'value', False), (('already_locked_owners', True, True, None, True, True, None, False"
            ", None), 'instance', 'factory', False), (('exit_feeding_owners', True, True, None, True, True, None, False"
            ", None), 'instance', 'value', False)), 'short'), ((False,), (), ('add',), (False, False), ((), (), False, "
            "False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.hoisting.loopstate', 'LoopMutations'),
    ),
)
def _process_dataclass__2e3e3f58972cb4e7ea98400878b33c1db7fb6bf5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__exit_feeding_owners__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__obj_lock_ok__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__factory__already_locked_owners__ = __dc_gen__spec__.fields[13].default_factory
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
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
                    self.nc_ok == other.nc_ok and
                    self.heap_hoist_ok == other.heap_hoist_ok and
                    self.frame_safe_ok == other.frame_safe_ok and
                    self.has_delete_field == other.has_delete_field and
                    self.stored_offsets == other.stored_offsets and
                    self.stored_member_ranges == other.stored_member_ranges and
                    self.has_dict_mut == other.has_dict_mut and
                    self.has_list_mut == other.has_list_mut and
                    self.has_set_mut == other.has_set_mut and
                    self.has_array_mut == other.has_array_mut and
                    self.has_call_c == other.has_call_c and
                    self.killed_in_loop == other.killed_in_loop and
                    self.obj_lock_ok == other.obj_lock_ok and
                    self.already_locked_owners == other.already_locked_owners and
                    self.exit_feeding_owners == other.exit_feeding_owners
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('nc_ok', 'heap_hoist_ok', 'frame_safe_ok', 'has_delete_field', 'stored_offsets', 'stored_member_ranges', 'has_dict_mut', 'has_list_mut', 'has_set_mut', 'has_array_mut', 'has_call_c', 'killed_in_loop', 'obj_lock_ok', 'already_locked_owners', 'exit_feeding_owners'))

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
                self.nc_ok,
                self.heap_hoist_ok,
                self.frame_safe_ok,
                self.has_delete_field,
                self.stored_offsets,
                self.stored_member_ranges,
                self.has_dict_mut,
                self.has_list_mut,
                self.has_set_mut,
                self.has_array_mut,
                self.has_call_c,
                self.killed_in_loop,
                self.obj_lock_ok,
                self.already_locked_owners,
                self.exit_feeding_owners,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            nc_ok,
            heap_hoist_ok,
            frame_safe_ok,
            has_delete_field,
            stored_offsets,
            stored_member_ranges,
            has_dict_mut,
            has_list_mut,
            has_set_mut,
            has_array_mut,
            has_call_c,
            killed_in_loop,
            obj_lock_ok=__dc_gen__init__default__obj_lock_ok__,
            already_locked_owners=__dc_gen__HAS_DEFAULT_FACTORY__,
            exit_feeding_owners=__dc_gen__init__default__exit_feeding_owners__,
        ):
            __dc_gen__object_setattr__(self, 'nc_ok', nc_ok)
            __dc_gen__object_setattr__(self, 'heap_hoist_ok', heap_hoist_ok)
            __dc_gen__object_setattr__(self, 'frame_safe_ok', frame_safe_ok)
            __dc_gen__object_setattr__(self, 'has_delete_field', has_delete_field)
            __dc_gen__object_setattr__(self, 'stored_offsets', stored_offsets)
            __dc_gen__object_setattr__(self, 'stored_member_ranges', stored_member_ranges)
            __dc_gen__object_setattr__(self, 'has_dict_mut', has_dict_mut)
            __dc_gen__object_setattr__(self, 'has_list_mut', has_list_mut)
            __dc_gen__object_setattr__(self, 'has_set_mut', has_set_mut)
            __dc_gen__object_setattr__(self, 'has_array_mut', has_array_mut)
            __dc_gen__object_setattr__(self, 'has_call_c', has_call_c)
            __dc_gen__object_setattr__(self, 'killed_in_loop', killed_in_loop)
            __dc_gen__object_setattr__(self, 'obj_lock_ok', obj_lock_ok)
            __dc_gen__object_setattr__(self, 'already_locked_owners', __dc_gen__init__factory__already_locked_owners__() if already_locked_owners is __dc_gen__HAS_DEFAULT_FACTORY__ else already_locked_owners)
            __dc_gen__object_setattr__(self, 'exit_feeding_owners', exit_feeding_owners)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'nc_ok',
                'heap_hoist_ok',
                'frame_safe_ok',
                'has_delete_field',
                'stored_offsets',
                'stored_member_ranges',
                'has_dict_mut',
                'has_list_mut',
                'has_set_mut',
                'has_array_mut',
                'has_call_c',
                'killed_in_loop',
                'obj_lock_ok',
                'already_locked_owners',
                'exit_feeding_owners',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.nc_ok)) is not None:
                parts.append(f"nc_ok={s}")
            if (s := __dc_gen__short_repr__(self.heap_hoist_ok)) is not None:
                parts.append(f"heap_hoist_ok={s}")
            if (s := __dc_gen__short_repr__(self.frame_safe_ok)) is not None:
                parts.append(f"frame_safe_ok={s}")
            if (s := __dc_gen__short_repr__(self.has_delete_field)) is not None:
                parts.append(f"has_delete_field={s}")
            if (s := __dc_gen__short_repr__(self.stored_offsets)) is not None:
                parts.append(f"stored_offsets={s}")
            if (s := __dc_gen__short_repr__(self.stored_member_ranges)) is not None:
                parts.append(f"stored_member_ranges={s}")
            if (s := __dc_gen__short_repr__(self.has_dict_mut)) is not None:
                parts.append(f"has_dict_mut={s}")
            if (s := __dc_gen__short_repr__(self.has_list_mut)) is not None:
                parts.append(f"has_list_mut={s}")
            if (s := __dc_gen__short_repr__(self.has_set_mut)) is not None:
                parts.append(f"has_set_mut={s}")
            if (s := __dc_gen__short_repr__(self.has_array_mut)) is not None:
                parts.append(f"has_array_mut={s}")
            if (s := __dc_gen__short_repr__(self.has_call_c)) is not None:
                parts.append(f"has_call_c={s}")
            if (s := __dc_gen__short_repr__(self.killed_in_loop)) is not None:
                parts.append(f"killed_in_loop={s}")
            if (s := __dc_gen__short_repr__(self.obj_lock_ok)) is not None:
                parts.append(f"obj_lock_ok={s}")
            if (s := __dc_gen__short_repr__(self.already_locked_owners)) is not None:
                parts.append(f"already_locked_owners={s}")
            if (s := __dc_gen__short_repr__(self.exit_feeding_owners)) is not None:
                parts.append(f"exit_feeding_owners={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0647384027f2a263ad1f41046a6ad33f43f9f9e5',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('graph', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('order', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('"
            "block', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('idx', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('state', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', 'short'), (('val_local', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'missing', 'short'), (('repl', True, True, None, True, False, None, "
            "False, None), 'instance', 'missing', 'short'), (('kept', True, True, None, True, False, None, False, None)"
            ", 'instance', 'missing', 'short'), (('skip_ops', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', 'short'), (('changed', True, True, None, True, False, None, False, None), 'instance', 'va"
            "lue', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,),"
            " (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.loadrules', 'MutForwardCtx'),
    ),
)
def _process_dataclass__0647384027f2a263ad1f41046a6ad33f43f9f9e5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__changed__ = __dc_gen__spec__.fields[9].default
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
                    self.graph == other.graph and
                    self.order == other.order and
                    self.block == other.block and
                    self.idx == other.idx and
                    self.state == other.state and
                    self.val_local == other.val_local and
                    self.repl == other.repl and
                    self.kept == other.kept and
                    self.skip_ops == other.skip_ops and
                    self.changed == other.changed
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            graph,
            order,
            block,
            idx,
            state,
            val_local,
            repl,
            kept,
            skip_ops,
            changed=__dc_gen__init__default__changed__,
        ):
            self.graph = graph
            self.order = order
            self.block = block
            self.idx = idx
            self.state = state
            self.val_local = val_local
            self.repl = repl
            self.kept = kept
            self.skip_ops = skip_ops
            self.changed = changed

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'graph',
                'order',
                'block',
                'idx',
                'state',
                'val_local',
                'repl',
                'kept',
                'skip_ops',
                'changed',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.graph)) is not None:
                parts.append(f"graph={s}")
            if (s := __dc_gen__short_repr__(self.order)) is not None:
                parts.append(f"order={s}")
            if (s := __dc_gen__short_repr__(self.block)) is not None:
                parts.append(f"block={s}")
            parts.append(f"idx={self.idx!r}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.val_local)) is not None:
                parts.append(f"val_local={s}")
            if (s := __dc_gen__short_repr__(self.repl)) is not None:
                parts.append(f"repl={s}")
            if (s := __dc_gen__short_repr__(self.kept)) is not None:
                parts.append(f"kept={s}")
            if (s := __dc_gen__short_repr__(self.skip_ops)) is not None:
                parts.append(f"skip_ops={s}")
            parts.append(f"changed={self.changed!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ce97884fe9639f93e2bc6fe0054b3a9e52613861',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('alive', True, True, None, True, False, None, False, None), 'instance', 'factory', Fa"
            "lse), (('fields', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('glo"
            "bs', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('titems', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'factory', False), (('typeofs', True, True, None, "
            "True, False, None, False, None), 'instance', 'factory', False), (('mlens', True, True, None, True, False, "
            "None, False, None), 'instance', 'factory', False), (('sfields', True, True, None, True, False, None, False"
            ", None), 'instance', 'factory', False), (('ditems', True, True, None, True, False, None, False, None), 'in"
            "stance', 'factory', False), (('dgets', True, True, None, True, False, None, False, None), 'instance', 'fac"
            "tory', False), (('dcontains', True, True, None, True, False, None, False, None), 'instance', 'factory', Fa"
            "lse), (('members', True, True, None, True, False, None, False, None), 'instance', 'factory', False)), Fals"
            "e), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,),"
            " (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.loadrules', 'MutLoadState'),
    ),
)
def _process_dataclass__ce97884fe9639f93e2bc6fe0054b3a9e52613861():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__factory__alive__ = __dc_gen__spec__.fields[0].default_factory
        __dc_gen__init__factory__dcontains__ = __dc_gen__spec__.fields[9].default_factory
        __dc_gen__init__factory__dgets__ = __dc_gen__spec__.fields[8].default_factory
        __dc_gen__init__factory__ditems__ = __dc_gen__spec__.fields[7].default_factory
        __dc_gen__init__factory__fields__ = __dc_gen__spec__.fields[1].default_factory
        __dc_gen__init__factory__globs__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__init__factory__members__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory__mlens__ = __dc_gen__spec__.fields[5].default_factory
        __dc_gen__init__factory__sfields__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__titems__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__typeofs__ = __dc_gen__spec__.fields[4].default_factory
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
                    self.alive == other.alive and
                    self.fields == other.fields and
                    self.globs == other.globs and
                    self.titems == other.titems and
                    self.typeofs == other.typeofs and
                    self.mlens == other.mlens and
                    self.sfields == other.sfields and
                    self.ditems == other.ditems and
                    self.dgets == other.dgets and
                    self.dcontains == other.dcontains and
                    self.members == other.members
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            alive=__dc_gen__HAS_DEFAULT_FACTORY__,
            fields=__dc_gen__HAS_DEFAULT_FACTORY__,
            globs=__dc_gen__HAS_DEFAULT_FACTORY__,
            titems=__dc_gen__HAS_DEFAULT_FACTORY__,
            typeofs=__dc_gen__HAS_DEFAULT_FACTORY__,
            mlens=__dc_gen__HAS_DEFAULT_FACTORY__,
            sfields=__dc_gen__HAS_DEFAULT_FACTORY__,
            ditems=__dc_gen__HAS_DEFAULT_FACTORY__,
            dgets=__dc_gen__HAS_DEFAULT_FACTORY__,
            dcontains=__dc_gen__HAS_DEFAULT_FACTORY__,
            members=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.alive = __dc_gen__init__factory__alive__() if alive is __dc_gen__HAS_DEFAULT_FACTORY__ else alive
            self.fields = __dc_gen__init__factory__fields__() if fields is __dc_gen__HAS_DEFAULT_FACTORY__ else fields
            self.globs = __dc_gen__init__factory__globs__() if globs is __dc_gen__HAS_DEFAULT_FACTORY__ else globs
            self.titems = __dc_gen__init__factory__titems__() if titems is __dc_gen__HAS_DEFAULT_FACTORY__ else titems
            self.typeofs = __dc_gen__init__factory__typeofs__() if typeofs is __dc_gen__HAS_DEFAULT_FACTORY__ else typeofs
            self.mlens = __dc_gen__init__factory__mlens__() if mlens is __dc_gen__HAS_DEFAULT_FACTORY__ else mlens
            self.sfields = __dc_gen__init__factory__sfields__() if sfields is __dc_gen__HAS_DEFAULT_FACTORY__ else sfields
            self.ditems = __dc_gen__init__factory__ditems__() if ditems is __dc_gen__HAS_DEFAULT_FACTORY__ else ditems
            self.dgets = __dc_gen__init__factory__dgets__() if dgets is __dc_gen__HAS_DEFAULT_FACTORY__ else dgets
            self.dcontains = __dc_gen__init__factory__dcontains__() if dcontains is __dc_gen__HAS_DEFAULT_FACTORY__ else dcontains
            self.members = __dc_gen__init__factory__members__() if members is __dc_gen__HAS_DEFAULT_FACTORY__ else members

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'alive',
                'fields',
                'globs',
                'titems',
                'typeofs',
                'mlens',
                'sfields',
                'ditems',
                'dgets',
                'dcontains',
                'members',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"alive={self.alive!r}, "
                f"fields={self.fields!r}, "
                f"globs={self.globs!r}, "
                f"titems={self.titems!r}, "
                f"typeofs={self.typeofs!r}, "
                f"mlens={self.mlens!r}, "
                f"sfields={self.sfields!r}, "
                f"ditems={self.ditems!r}, "
                f"dgets={self.dgets!r}, "
                f"dcontains={self.dcontains!r}, "
                f"members={self.members!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8c1e6f77c62a370e6726d9996dc66569d9f36815',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('allocs', True, True, None, True, False, None, False, None), 'instance', 'missing', '"
            "short'), (('loaded_locals', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('swap_locals', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'),"
            " (('arg_uses', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('phi_"
            "used', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('term_used', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('killed_vals', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('written_locals', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('local_write_cnt', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('val_store_locals', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('has_local_mut_gen', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('set_n"
            "one',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.loads', '_WriteOnceFacts'),
    ),
)
def _process_dataclass__8c1e6f77c62a370e6726d9996dc66569d9f36815():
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
                    self.allocs == other.allocs and
                    self.loaded_locals == other.loaded_locals and
                    self.swap_locals == other.swap_locals and
                    self.arg_uses == other.arg_uses and
                    self.phi_used == other.phi_used and
                    self.term_used == other.term_used and
                    self.killed_vals == other.killed_vals and
                    self.written_locals == other.written_locals and
                    self.local_write_cnt == other.local_write_cnt and
                    self.val_store_locals == other.val_store_locals and
                    self.has_local_mut_gen == other.has_local_mut_gen
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            allocs,
            loaded_locals,
            swap_locals,
            arg_uses,
            phi_used,
            term_used,
            killed_vals,
            written_locals,
            local_write_cnt,
            val_store_locals,
            has_local_mut_gen,
        ):
            self.allocs = allocs
            self.loaded_locals = loaded_locals
            self.swap_locals = swap_locals
            self.arg_uses = arg_uses
            self.phi_used = phi_used
            self.term_used = term_used
            self.killed_vals = killed_vals
            self.written_locals = written_locals
            self.local_write_cnt = local_write_cnt
            self.val_store_locals = val_store_locals
            self.has_local_mut_gen = has_local_mut_gen

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'allocs',
                'loaded_locals',
                'swap_locals',
                'arg_uses',
                'phi_used',
                'term_used',
                'killed_vals',
                'written_locals',
                'local_write_cnt',
                'val_store_locals',
                'has_local_mut_gen',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.allocs)) is not None:
                parts.append(f"allocs={s}")
            if (s := __dc_gen__short_repr__(self.loaded_locals)) is not None:
                parts.append(f"loaded_locals={s}")
            if (s := __dc_gen__short_repr__(self.swap_locals)) is not None:
                parts.append(f"swap_locals={s}")
            if (s := __dc_gen__short_repr__(self.arg_uses)) is not None:
                parts.append(f"arg_uses={s}")
            if (s := __dc_gen__short_repr__(self.phi_used)) is not None:
                parts.append(f"phi_used={s}")
            if (s := __dc_gen__short_repr__(self.term_used)) is not None:
                parts.append(f"term_used={s}")
            if (s := __dc_gen__short_repr__(self.killed_vals)) is not None:
                parts.append(f"killed_vals={s}")
            if (s := __dc_gen__short_repr__(self.written_locals)) is not None:
                parts.append(f"written_locals={s}")
            if (s := __dc_gen__short_repr__(self.local_write_cnt)) is not None:
                parts.append(f"local_write_cnt={s}")
            if (s := __dc_gen__short_repr__(self.val_store_locals)) is not None:
                parts.append(f"val_store_locals={s}")
            parts.append(f"has_local_mut_gen={self.has_local_mut_gen!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e18bbf288a64e3c5348c9439c02eb1bc62d9a627',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('block', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('backed', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sfi"
            "elds', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('val_in_local',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('scalar_no_fin', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', False), (('for_iter_seq_loads', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', False), (('backed_locals', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('loop_backed_locals', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('dup_cache', True, True, None, "
            "True, False, None, False, None), 'instance', 'factory', False), (('_by_owner_base', False, True, None, Tru"
            "e, False, None, False, None), 'instance', 'factory', False), (('_by_tag', False, True, None, True, False, "
            "None, False, None), 'instance', 'factory', False), (('_by_own_local', False, True, None, True, False, None"
            ", False, None), 'instance', 'factory', False), (('_any_mut_keys', False, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'factory', False), (('_field_keys', False, True, None, True, False, None, False, N"
            "one), 'instance', 'factory', False), (('_local_to_vals', False, True, None, True, False, None, False, None"
            "), 'instance', 'factory', False), (('_sfields_by_off', False, True, None, True, False, None, False, None),"
            " 'instance', 'factory', False)), 'short'), ((False,), (), ('set_none',), (False, True), ((), (), False, Fa"
            "lse), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.passes.refcounts.quietrules', 'QuietCtx'),
    ),
)
def _process_dataclass__e18bbf288a64e3c5348c9439c02eb1bc62d9a627():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__factory___any_mut_keys__ = __dc_gen__spec__.fields[12].default_factory
        __dc_gen__init__factory___by_own_local__ = __dc_gen__spec__.fields[11].default_factory
        __dc_gen__init__factory___by_owner_base__ = __dc_gen__spec__.fields[9].default_factory
        __dc_gen__init__factory___by_tag__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory___field_keys__ = __dc_gen__spec__.fields[13].default_factory
        __dc_gen__init__factory___local_to_vals__ = __dc_gen__spec__.fields[14].default_factory
        __dc_gen__init__factory___sfields_by_off__ = __dc_gen__spec__.fields[15].default_factory
        __dc_gen__init__factory__dup_cache__ = __dc_gen__spec__.fields[8].default_factory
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
                    self.block == other.block and
                    self.backed == other.backed and
                    self.sfields == other.sfields and
                    self.val_in_local == other.val_in_local and
                    self.scalar_no_fin == other.scalar_no_fin and
                    self.for_iter_seq_loads == other.for_iter_seq_loads and
                    self.backed_locals == other.backed_locals and
                    self.loop_backed_locals == other.loop_backed_locals and
                    self.dup_cache == other.dup_cache and
                    self._by_owner_base == other._by_owner_base and
                    self._by_tag == other._by_tag and
                    self._by_own_local == other._by_own_local and
                    self._any_mut_keys == other._any_mut_keys and
                    self._field_keys == other._field_keys and
                    self._local_to_vals == other._local_to_vals and
                    self._sfields_by_off == other._sfields_by_off
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            block,
            backed,
            sfields,
            val_in_local,
            scalar_no_fin,
            for_iter_seq_loads,
            backed_locals,
            loop_backed_locals,
            dup_cache=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.block = block
            self.backed = backed
            self.sfields = sfields
            self.val_in_local = val_in_local
            self.scalar_no_fin = scalar_no_fin
            self.for_iter_seq_loads = for_iter_seq_loads
            self.backed_locals = backed_locals
            self.loop_backed_locals = loop_backed_locals
            self.dup_cache = __dc_gen__init__factory__dup_cache__() if dup_cache is __dc_gen__HAS_DEFAULT_FACTORY__ else dup_cache
            self._by_owner_base = __dc_gen__init__factory___by_owner_base__()
            self._by_tag = __dc_gen__init__factory___by_tag__()
            self._by_own_local = __dc_gen__init__factory___by_own_local__()
            self._any_mut_keys = __dc_gen__init__factory___any_mut_keys__()
            self._field_keys = __dc_gen__init__factory___field_keys__()
            self._local_to_vals = __dc_gen__init__factory___local_to_vals__()
            self._sfields_by_off = __dc_gen__init__factory___sfields_by_off__()
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'block',
                'backed',
                'sfields',
                'val_in_local',
                'scalar_no_fin',
                'for_iter_seq_loads',
                'backed_locals',
                'loop_backed_locals',
                'dup_cache',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.block)) is not None:
                parts.append(f"block={s}")
            if (s := __dc_gen__short_repr__(self.backed)) is not None:
                parts.append(f"backed={s}")
            if (s := __dc_gen__short_repr__(self.sfields)) is not None:
                parts.append(f"sfields={s}")
            if (s := __dc_gen__short_repr__(self.val_in_local)) is not None:
                parts.append(f"val_in_local={s}")
            if (s := __dc_gen__short_repr__(self.scalar_no_fin)) is not None:
                parts.append(f"scalar_no_fin={s}")
            if (s := __dc_gen__short_repr__(self.for_iter_seq_loads)) is not None:
                parts.append(f"for_iter_seq_loads={s}")
            if (s := __dc_gen__short_repr__(self.backed_locals)) is not None:
                parts.append(f"backed_locals={s}")
            if (s := __dc_gen__short_repr__(self.loop_backed_locals)) is not None:
                parts.append(f"loop_backed_locals={s}")
            if (s := __dc_gen__short_repr__(self.dup_cache)) is not None:
                parts.append(f"dup_cache={s}")
            if (s := __dc_gen__short_repr__(self._by_owner_base)) is not None:
                parts.append(f"_by_owner_base={s}")
            if (s := __dc_gen__short_repr__(self._by_tag)) is not None:
                parts.append(f"_by_tag={s}")
            if (s := __dc_gen__short_repr__(self._by_own_local)) is not None:
                parts.append(f"_by_own_local={s}")
            if (s := __dc_gen__short_repr__(self._any_mut_keys)) is not None:
                parts.append(f"_any_mut_keys={s}")
            if (s := __dc_gen__short_repr__(self._field_keys)) is not None:
                parts.append(f"_field_keys={s}")
            if (s := __dc_gen__short_repr__(self._local_to_vals)) is not None:
                parts.append(f"_local_to_vals={s}")
            if (s := __dc_gen__short_repr__(self._sfields_by_off)) is not None:
                parts.append(f"_sfields_by_off={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a20e7c3bbd3f19ff0e5c12cc4ef794d006e50c51',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('code', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('cls', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'value', False), (('addr', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'value', False), (('func', True, True, None, False, False, Non"
            "e, False, None), 'instance', 'value', False), (('arg0_cls', True, True, None, False, False, None, False, N"
            "one), 'instance', 'value', False), (('arg0_impure_tuple', True, True, None, False, False, None, False, Non"
            "e), 'instance', 'value', False), (('funcs', True, True, None, False, False, None, False, None), 'instance'"
            ", 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,),"
            " (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.profiling.kinds.callees', 'Callee'),
    ),
)
def _process_dataclass__a20e7c3bbd3f19ff0e5c12cc4ef794d006e50c51():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__addr__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__arg0_cls__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__arg0_impure_tuple__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__code__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__func__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__funcs__ = __dc_gen__spec__.fields[7].default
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
                    self.code == other.code and
                    self.cls == other.cls and
                    self.addr == other.addr
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('kind', 'code', 'cls', 'addr', 'func', 'arg0_cls', 'arg0_impure_tuple', 'funcs'))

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
                self.code,
                self.cls,
                self.addr,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
            code=__dc_gen__init__default__code__,
            cls=__dc_gen__init__default__cls__,
            addr=__dc_gen__init__default__addr__,
            func=__dc_gen__init__default__func__,
            arg0_cls=__dc_gen__init__default__arg0_cls__,
            arg0_impure_tuple=__dc_gen__init__default__arg0_impure_tuple__,
            funcs=__dc_gen__init__default__funcs__,
        ):
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'code', code)
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'func', func)
            __dc_gen__object_setattr__(self, 'arg0_cls', arg0_cls)
            __dc_gen__object_setattr__(self, 'arg0_impure_tuple', arg0_impure_tuple)
            __dc_gen__object_setattr__(self, 'funcs', funcs)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
                'code',
                'cls',
                'addr',
                'func',
                'arg0_cls',
                'arg0_impure_tuple',
                'funcs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}, "
                f"code={self.code!r}, "
                f"cls={self.cls!r}, "
                f"addr={self.addr!r}, "
                f"func={self.func!r}, "
                f"arg0_cls={self.arg0_cls!r}, "
                f"arg0_impure_tuple={self.arg0_impure_tuple!r}, "
                f"funcs={self.funcs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='86152d8d31e7216cf605d6579b27b9f348737b05',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('types', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('cls', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('number', "
            "True, True, None, True, False, None, False, None), 'instance', 'value', False), (('big_int', True, True, N"
            "one, True, False, None, False, None), 'instance', 'value', False), (('array_elem', True, True, None, True,"
            " False, None, False, None), 'instance', 'value', False), (('array_tc', True, True, None, True, False, None"
            ", False, None), 'instance', 'value', False), (('impure_tuple', True, True, None, True, False, None, False,"
            " None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, Fal"
            "se), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.profiling.kinds.operand_types', 'Seen'),
    ),
)
def _process_dataclass__86152d8d31e7216cf605d6579b27b9f348737b05():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__array_elem__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__array_tc__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__big_int__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__impure_tuple__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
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
                    self.types == other.types and
                    self.cls == other.cls and
                    self.number == other.number and
                    self.big_int == other.big_int and
                    self.array_elem == other.array_elem and
                    self.array_tc == other.array_tc and
                    self.impure_tuple == other.impure_tuple
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('types', 'cls', 'number', 'big_int', 'array_elem', 'array_tc', 'impure_tuple'))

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
                self.types,
                self.cls,
                self.number,
                self.big_int,
                self.array_elem,
                self.array_tc,
                self.impure_tuple,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            types,
            cls=__dc_gen__init__default__cls__,
            number=__dc_gen__init__default__number__,
            big_int=__dc_gen__init__default__big_int__,
            array_elem=__dc_gen__init__default__array_elem__,
            array_tc=__dc_gen__init__default__array_tc__,
            impure_tuple=__dc_gen__init__default__impure_tuple__,
        ):
            __dc_gen__object_setattr__(self, 'types', types)
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'number', number)
            __dc_gen__object_setattr__(self, 'big_int', big_int)
            __dc_gen__object_setattr__(self, 'array_elem', array_elem)
            __dc_gen__object_setattr__(self, 'array_tc', array_tc)
            __dc_gen__object_setattr__(self, 'impure_tuple', impure_tuple)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'types',
                'cls',
                'number',
                'big_int',
                'array_elem',
                'array_tc',
                'impure_tuple',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"types={self.types!r}, "
                f"cls={self.cls!r}, "
                f"number={self.number!r}, "
                f"big_int={self.big_int!r}, "
                f"array_elem={self.array_elem!r}, "
                f"array_tc={self.array_tc!r}, "
                f"impure_tuple={self.impure_tuple!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b71891c604e9c433ee25ec4be41005fc54d3817a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('things', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('cls', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('second',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False), (('itself', True, True, N"
            "one, True, False, None, False, None), 'instance', 'value', False), (('types', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False), (('itself_classes', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), F"
            "alse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.profiling.kinds.receivers', 'Receiver'),
    ),
)
def _process_dataclass__b71891c604e9c433ee25ec4be41005fc54d3817a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__itself__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__itself_classes__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__second__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__types__ = __dc_gen__spec__.fields[4].default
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
                    self.things == other.things and
                    self.cls == other.cls and
                    self.second == other.second and
                    self.itself == other.itself and
                    self.types == other.types and
                    self.itself_classes == other.itself_classes
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('things', 'cls', 'second', 'itself', 'types', 'itself_classes'))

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
                self.things,
                self.cls,
                self.second,
                self.itself,
                self.types,
                self.itself_classes,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            things,
            cls=__dc_gen__init__default__cls__,
            second=__dc_gen__init__default__second__,
            itself=__dc_gen__init__default__itself__,
            types=__dc_gen__init__default__types__,
            itself_classes=__dc_gen__init__default__itself_classes__,
        ):
            __dc_gen__object_setattr__(self, 'things', things)
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'second', second)
            __dc_gen__object_setattr__(self, 'itself', itself)
            __dc_gen__object_setattr__(self, 'types', types)
            __dc_gen__object_setattr__(self, 'itself_classes', itself_classes)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'things',
                'cls',
                'second',
                'itself',
                'types',
                'itself_classes',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"things={self.things!r}, "
                f"cls={self.cls!r}, "
                f"second={self.second!r}, "
                f"itself={self.itself!r}, "
                f"types={self.types!r}, "
                f"itself_classes={self.itself_classes!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e78348717d54c77e8be1cda62670353bf8941202',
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
            ", True, False, None, False, None), 'class_var', 'value', False), (('probe', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', False), (('instr', True, True, None, True, True, None, False, N"
            "one), 'instance', 'missing', 'short'), (('words', True, True, None, True, True, None, False, None), 'insta"
            "nce', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (F"
            "alse,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.profiling.recording', 'Record'),
    ),
)
def _process_dataclass__e78348717d54c77e8be1cda62670353bf8941202():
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
            probe,
            instr,
            words,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.probe = probe
            self.instr = instr
            self.words = words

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
                'probe',
                'instr',
                'words',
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
            parts.append(f"probe={self.probe!r}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"words={self.words!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bdd447d9f2aac295c471a863a4987e876fd655fa',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('leave', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('side', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.compiling', 'Forcing'),
    ),
)
def _process_dataclass__bdd447d9f2aac295c471a863a4987e876fd655fa():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__leave__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__side__ = __dc_gen__spec__.fields[1].default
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
                    self.leave == other.leave and
                    self.side == other.side
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('leave', 'side'))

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
                self.leave,
                self.side,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            leave=__dc_gen__init__default__leave__,
            side=__dc_gen__init__default__side__,
        ):
            __dc_gen__object_setattr__(self, 'leave', leave)
            __dc_gen__object_setattr__(self, 'side', side)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'leave',
                'side',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"leave={self.leave!r}, "
                f"side={self.side!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5141628126c6c94b1ce31bd34bd2fc892805d69a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('machine', True, True, None, True, False, None, False, None), 'instance', 'missing', '"
            "short'), (('graph', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (("
            "'text', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('typed', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('generic', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('leaves', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'missing', False), (('sides', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'missing', False), (('body_cells', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'missing', 'short'), (('site_words', True, True, None, True, False, None, False, None), 'i"
            "nstance', 'missing', 'short'), (('deps', True, True, None, True, False, None, False, None), 'instance', 'v"
            "alue', 'short'), (('frameless_machine', True, True, None, True, False, None, False, None), 'instance', 'va"
            "lue', 'short'), (('frameless_keepalive', True, True, None, True, False, None, False, None), 'instance', 'v"
            "alue', 'short'), (('deferred_tuples', True, True, None, True, False, None, False, None), 'instance', 'valu"
            "e', 'short'), (('fl_wait_states', True, True, None, True, False, None, False, None), 'instance', 'value', "
            "'short'), (('unboxed_machine', True, True, None, True, False, None, False, None), 'instance', 'value', 'sh"
            "ort'), (('unboxed_sig', True, True, None, True, False, None, False, None), 'instance', 'value', False), (("
            "'unboxed_ret_shape', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('"
            "unboxed_keepalive', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('u"
            "b_wait_states', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('deopt"
            "_table', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('deopt_table_"
            "bytes', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,)"
            ", (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.compiling', 'Generated'),
    ),
)
def _process_dataclass__5141628126c6c94b1ce31bd34bd2fc892805d69a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__deferred_tuples__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__deopt_table__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__deopt_table_bytes__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__deps__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__fl_wait_states__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__frameless_keepalive__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__frameless_machine__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__ub_wait_states__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__unboxed_keepalive__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__unboxed_machine__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__unboxed_ret_shape__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__unboxed_sig__ = __dc_gen__spec__.fields[15].default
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
                    self.machine == other.machine and
                    self.graph == other.graph and
                    self.text == other.text and
                    self.typed == other.typed and
                    self.generic == other.generic and
                    self.leaves == other.leaves and
                    self.sides == other.sides and
                    self.body_cells == other.body_cells and
                    self.site_words == other.site_words and
                    self.deps == other.deps and
                    self.frameless_machine == other.frameless_machine and
                    self.frameless_keepalive == other.frameless_keepalive and
                    self.deferred_tuples == other.deferred_tuples and
                    self.fl_wait_states == other.fl_wait_states and
                    self.unboxed_machine == other.unboxed_machine and
                    self.unboxed_sig == other.unboxed_sig and
                    self.unboxed_ret_shape == other.unboxed_ret_shape and
                    self.unboxed_keepalive == other.unboxed_keepalive and
                    self.ub_wait_states == other.ub_wait_states and
                    self.deopt_table == other.deopt_table and
                    self.deopt_table_bytes == other.deopt_table_bytes
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('machine', 'graph', 'text', 'typed', 'generic', 'leaves', 'sides', 'body_cells', 'site_words', 'deps', 'frameless_machine', 'frameless_keepalive', 'deferred_tuples', 'fl_wait_states', 'unboxed_machine', 'unboxed_sig', 'unboxed_ret_shape', 'unboxed_keepalive', 'ub_wait_states', 'deopt_table', 'deopt_table_bytes'))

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
                self.machine,
                self.graph,
                self.text,
                self.typed,
                self.generic,
                self.leaves,
                self.sides,
                self.body_cells,
                self.site_words,
                self.deps,
                self.frameless_machine,
                self.frameless_keepalive,
                self.deferred_tuples,
                self.fl_wait_states,
                self.unboxed_machine,
                self.unboxed_sig,
                self.unboxed_ret_shape,
                self.unboxed_keepalive,
                self.ub_wait_states,
                self.deopt_table,
                self.deopt_table_bytes,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            machine,
            graph,
            text,
            typed,
            generic,
            leaves,
            sides,
            body_cells,
            site_words,
            deps=__dc_gen__init__default__deps__,
            frameless_machine=__dc_gen__init__default__frameless_machine__,
            frameless_keepalive=__dc_gen__init__default__frameless_keepalive__,
            deferred_tuples=__dc_gen__init__default__deferred_tuples__,
            fl_wait_states=__dc_gen__init__default__fl_wait_states__,
            unboxed_machine=__dc_gen__init__default__unboxed_machine__,
            unboxed_sig=__dc_gen__init__default__unboxed_sig__,
            unboxed_ret_shape=__dc_gen__init__default__unboxed_ret_shape__,
            unboxed_keepalive=__dc_gen__init__default__unboxed_keepalive__,
            ub_wait_states=__dc_gen__init__default__ub_wait_states__,
            deopt_table=__dc_gen__init__default__deopt_table__,
            deopt_table_bytes=__dc_gen__init__default__deopt_table_bytes__,
        ):
            __dc_gen__object_setattr__(self, 'machine', machine)
            __dc_gen__object_setattr__(self, 'graph', graph)
            __dc_gen__object_setattr__(self, 'text', text)
            __dc_gen__object_setattr__(self, 'typed', typed)
            __dc_gen__object_setattr__(self, 'generic', generic)
            __dc_gen__object_setattr__(self, 'leaves', leaves)
            __dc_gen__object_setattr__(self, 'sides', sides)
            __dc_gen__object_setattr__(self, 'body_cells', body_cells)
            __dc_gen__object_setattr__(self, 'site_words', site_words)
            __dc_gen__object_setattr__(self, 'deps', deps)
            __dc_gen__object_setattr__(self, 'frameless_machine', frameless_machine)
            __dc_gen__object_setattr__(self, 'frameless_keepalive', frameless_keepalive)
            __dc_gen__object_setattr__(self, 'deferred_tuples', deferred_tuples)
            __dc_gen__object_setattr__(self, 'fl_wait_states', fl_wait_states)
            __dc_gen__object_setattr__(self, 'unboxed_machine', unboxed_machine)
            __dc_gen__object_setattr__(self, 'unboxed_sig', unboxed_sig)
            __dc_gen__object_setattr__(self, 'unboxed_ret_shape', unboxed_ret_shape)
            __dc_gen__object_setattr__(self, 'unboxed_keepalive', unboxed_keepalive)
            __dc_gen__object_setattr__(self, 'ub_wait_states', ub_wait_states)
            __dc_gen__object_setattr__(self, 'deopt_table', deopt_table)
            __dc_gen__object_setattr__(self, 'deopt_table_bytes', deopt_table_bytes)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'machine',
                'graph',
                'text',
                'typed',
                'generic',
                'leaves',
                'sides',
                'body_cells',
                'site_words',
                'deps',
                'frameless_machine',
                'frameless_keepalive',
                'deferred_tuples',
                'fl_wait_states',
                'unboxed_machine',
                'unboxed_sig',
                'unboxed_ret_shape',
                'unboxed_keepalive',
                'ub_wait_states',
                'deopt_table',
                'deopt_table_bytes',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.machine)) is not None:
                parts.append(f"machine={s}")
            if (s := __dc_gen__short_repr__(self.graph)) is not None:
                parts.append(f"graph={s}")
            if (s := __dc_gen__short_repr__(self.text)) is not None:
                parts.append(f"text={s}")
            parts.append(f"typed={self.typed!r}")
            parts.append(f"generic={self.generic!r}")
            parts.append(f"leaves={self.leaves!r}")
            parts.append(f"sides={self.sides!r}")
            if (s := __dc_gen__short_repr__(self.body_cells)) is not None:
                parts.append(f"body_cells={s}")
            if (s := __dc_gen__short_repr__(self.site_words)) is not None:
                parts.append(f"site_words={s}")
            if (s := __dc_gen__short_repr__(self.deps)) is not None:
                parts.append(f"deps={s}")
            if (s := __dc_gen__short_repr__(self.frameless_machine)) is not None:
                parts.append(f"frameless_machine={s}")
            if (s := __dc_gen__short_repr__(self.frameless_keepalive)) is not None:
                parts.append(f"frameless_keepalive={s}")
            if (s := __dc_gen__short_repr__(self.deferred_tuples)) is not None:
                parts.append(f"deferred_tuples={s}")
            if (s := __dc_gen__short_repr__(self.fl_wait_states)) is not None:
                parts.append(f"fl_wait_states={s}")
            if (s := __dc_gen__short_repr__(self.unboxed_machine)) is not None:
                parts.append(f"unboxed_machine={s}")
            parts.append(f"unboxed_sig={self.unboxed_sig!r}")
            if (s := __dc_gen__short_repr__(self.unboxed_ret_shape)) is not None:
                parts.append(f"unboxed_ret_shape={s}")
            if (s := __dc_gen__short_repr__(self.unboxed_keepalive)) is not None:
                parts.append(f"unboxed_keepalive={s}")
            if (s := __dc_gen__short_repr__(self.ub_wait_states)) is not None:
                parts.append(f"ub_wait_states={s}")
            if (s := __dc_gen__short_repr__(self.deopt_table)) is not None:
                parts.append(f"deopt_table={s}")
            parts.append(f"deopt_table_bytes={self.deopt_table_bytes!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2ece8e83af0df73b063d78f647a7a89c772cadca',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('tier', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('profile', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('profiles'"
            ", True, True, None, True, True, None, False, None), 'instance', 'value', 'or_none'), (('recording', True, "
            "True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('dicts', True, True, None, Tr"
            "ue, True, None, False, None), 'instance', 'value', 'short'), (('site_plans', True, True, None, True, True,"
            " None, False, None), 'instance', 'value', 'short'), (('observed', True, True, None, True, True, None, Fals"
            "e, None), 'instance', 'value', False), (('despecialize', True, True, None, True, True, None, False, None),"
            " 'instance', 'value', 'short'), (('big_ints', True, True, None, True, True, None, False, None), 'instance'"
            ", 'value', 'short'), (('managed_dict', True, True, None, True, True, None, False, None), 'instance', 'valu"
            "e', 'short'), (('spliced', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('use_deps', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('miss_store"
            "', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('callee_stores', Tru"
            "e, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('frameless_cache', True, T"
            "rue, None, True, True, None, False, None), 'instance', 'value', 'short'), (('unboxed_sig_cache', True, Tru"
            "e, None, True, True, None, False, None), 'instance', 'value', 'short'), (('unboxed_shapes', True, True, No"
            "ne, True, True, None, False, None), 'instance', 'value', 'short'), (('allow_instrumented', True, True, Non"
            "e, True, True, None, False, None), 'instance', 'value', False), (('inlining_config', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'value', 'short'), (('profitability', True, True, None, True, Tru"
            "e, None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('add',), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.compiling', 'Inputs'),
    ),
)
def _process_dataclass__2ece8e83af0df73b063d78f647a7a89c772cadca():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__allow_instrumented__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__big_ints__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__callee_stores__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__despecialize__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__dicts__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__frameless_cache__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__inlining_config__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__managed_dict__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__miss_store__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__profile__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__profiles__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__profitability__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__recording__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__site_plans__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__spliced__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__tier__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__unboxed_shapes__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__unboxed_sig_cache__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__use_deps__ = __dc_gen__spec__.fields[11].default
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
                    self.tier == other.tier and
                    self.profile == other.profile and
                    self.profiles == other.profiles and
                    self.recording == other.recording and
                    self.dicts == other.dicts and
                    self.site_plans == other.site_plans and
                    self.observed == other.observed and
                    self.despecialize == other.despecialize and
                    self.big_ints == other.big_ints and
                    self.managed_dict == other.managed_dict and
                    self.spliced == other.spliced and
                    self.use_deps == other.use_deps and
                    self.miss_store == other.miss_store and
                    self.callee_stores == other.callee_stores and
                    self.frameless_cache == other.frameless_cache and
                    self.unboxed_sig_cache == other.unboxed_sig_cache and
                    self.unboxed_shapes == other.unboxed_shapes and
                    self.allow_instrumented == other.allow_instrumented and
                    self.inlining_config == other.inlining_config and
                    self.profitability == other.profitability
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('tier', 'profile', 'profiles', 'recording', 'dicts', 'site_plans', 'observed', 'despecialize', 'big_ints', 'managed_dict', 'spliced', 'use_deps', 'miss_store', 'callee_stores', 'frameless_cache', 'unboxed_sig_cache', 'unboxed_shapes', 'allow_instrumented', 'inlining_config', 'profitability'))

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
                self.tier,
                self.profile,
                self.profiles,
                self.recording,
                self.dicts,
                self.site_plans,
                self.observed,
                self.despecialize,
                self.big_ints,
                self.managed_dict,
                self.spliced,
                self.use_deps,
                self.miss_store,
                self.callee_stores,
                self.frameless_cache,
                self.unboxed_sig_cache,
                self.unboxed_shapes,
                self.allow_instrumented,
                self.inlining_config,
                self.profitability,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            tier=__dc_gen__init__default__tier__,
            profile=__dc_gen__init__default__profile__,
            profiles=__dc_gen__init__default__profiles__,
            recording=__dc_gen__init__default__recording__,
            dicts=__dc_gen__init__default__dicts__,
            site_plans=__dc_gen__init__default__site_plans__,
            observed=__dc_gen__init__default__observed__,
            despecialize=__dc_gen__init__default__despecialize__,
            big_ints=__dc_gen__init__default__big_ints__,
            managed_dict=__dc_gen__init__default__managed_dict__,
            spliced=__dc_gen__init__default__spliced__,
            use_deps=__dc_gen__init__default__use_deps__,
            miss_store=__dc_gen__init__default__miss_store__,
            callee_stores=__dc_gen__init__default__callee_stores__,
            frameless_cache=__dc_gen__init__default__frameless_cache__,
            unboxed_sig_cache=__dc_gen__init__default__unboxed_sig_cache__,
            unboxed_shapes=__dc_gen__init__default__unboxed_shapes__,
            allow_instrumented=__dc_gen__init__default__allow_instrumented__,
            inlining_config=__dc_gen__init__default__inlining_config__,
            profitability=__dc_gen__init__default__profitability__,
        ):
            __dc_gen__object_setattr__(self, 'tier', tier)
            __dc_gen__object_setattr__(self, 'profile', profile)
            __dc_gen__object_setattr__(self, 'profiles', profiles)
            __dc_gen__object_setattr__(self, 'recording', recording)
            __dc_gen__object_setattr__(self, 'dicts', dicts)
            __dc_gen__object_setattr__(self, 'site_plans', site_plans)
            __dc_gen__object_setattr__(self, 'observed', observed)
            __dc_gen__object_setattr__(self, 'despecialize', despecialize)
            __dc_gen__object_setattr__(self, 'big_ints', big_ints)
            __dc_gen__object_setattr__(self, 'managed_dict', managed_dict)
            __dc_gen__object_setattr__(self, 'spliced', spliced)
            __dc_gen__object_setattr__(self, 'use_deps', use_deps)
            __dc_gen__object_setattr__(self, 'miss_store', miss_store)
            __dc_gen__object_setattr__(self, 'callee_stores', callee_stores)
            __dc_gen__object_setattr__(self, 'frameless_cache', frameless_cache)
            __dc_gen__object_setattr__(self, 'unboxed_sig_cache', unboxed_sig_cache)
            __dc_gen__object_setattr__(self, 'unboxed_shapes', unboxed_shapes)
            __dc_gen__object_setattr__(self, 'allow_instrumented', allow_instrumented)
            __dc_gen__object_setattr__(self, 'inlining_config', inlining_config)
            __dc_gen__object_setattr__(self, 'profitability', profitability)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'tier',
                'profile',
                'profiles',
                'recording',
                'dicts',
                'site_plans',
                'observed',
                'despecialize',
                'big_ints',
                'managed_dict',
                'spliced',
                'use_deps',
                'miss_store',
                'callee_stores',
                'frameless_cache',
                'unboxed_sig_cache',
                'unboxed_shapes',
                'allow_instrumented',
                'inlining_config',
                'profitability',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"tier={self.tier!r}")
            if (s := __dc_gen__short_repr__(self.profile)) is not None:
                parts.append(f"profile={s}")
            if (v := self.profiles) is not None:
                parts.append(f"profiles={v!r}")
            if (s := __dc_gen__short_repr__(self.recording)) is not None:
                parts.append(f"recording={s}")
            if (s := __dc_gen__short_repr__(self.dicts)) is not None:
                parts.append(f"dicts={s}")
            if (s := __dc_gen__short_repr__(self.site_plans)) is not None:
                parts.append(f"site_plans={s}")
            parts.append(f"observed={self.observed!r}")
            if (s := __dc_gen__short_repr__(self.despecialize)) is not None:
                parts.append(f"despecialize={s}")
            if (s := __dc_gen__short_repr__(self.big_ints)) is not None:
                parts.append(f"big_ints={s}")
            if (s := __dc_gen__short_repr__(self.managed_dict)) is not None:
                parts.append(f"managed_dict={s}")
            parts.append(f"spliced={self.spliced!r}")
            parts.append(f"use_deps={self.use_deps!r}")
            if (s := __dc_gen__short_repr__(self.miss_store)) is not None:
                parts.append(f"miss_store={s}")
            if (s := __dc_gen__short_repr__(self.callee_stores)) is not None:
                parts.append(f"callee_stores={s}")
            if (s := __dc_gen__short_repr__(self.frameless_cache)) is not None:
                parts.append(f"frameless_cache={s}")
            if (s := __dc_gen__short_repr__(self.unboxed_sig_cache)) is not None:
                parts.append(f"unboxed_sig_cache={s}")
            if (s := __dc_gen__short_repr__(self.unboxed_shapes)) is not None:
                parts.append(f"unboxed_shapes={s}")
            parts.append(f"allow_instrumented={self.allow_instrumented!r}")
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
    installer_sha1='1d65d781a2b32cb3a1fac6809b89c5ecde9b02db',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('mode', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('large_blocks', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), "
            "((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.compiling', 'RefcountLoweringConfig'),
    ),
)
def _process_dataclass__1d65d781a2b32cb3a1fac6809b89c5ecde9b02db():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__large_blocks__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__mode__ = __dc_gen__spec__.fields[0].default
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
                    self.mode == other.mode and
                    self.large_blocks == other.large_blocks
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('mode', 'large_blocks'))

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
                self.mode,
                self.large_blocks,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            mode=__dc_gen__init__default__mode__,
            large_blocks=__dc_gen__init__default__large_blocks__,
        ):
            __dc_gen__object_setattr__(self, 'mode', mode)
            __dc_gen__object_setattr__(self, 'large_blocks', large_blocks)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'mode',
                'large_blocks',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"mode={self.mode!r}, "
                f"large_blocks={self.large_blocks!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cedd9011b267b357102d4266fccd0ad6d4436f40',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('mem', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('md', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('callees', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('callee_big_ints', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('callee_despecialized', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('callee_managed_dict', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('callee_splice_rev', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('waited_for', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('report', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False)), 'short'), ((False,), (), ('add',), (False, F"
            "alse), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.engine', '_CleanCompileData'),
    ),
)
def _process_dataclass__cedd9011b267b357102d4266fccd0ad6d4436f40():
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
                    self.callees == other.callees and
                    self.callee_big_ints == other.callee_big_ints and
                    self.callee_despecialized == other.callee_despecialized and
                    self.callee_managed_dict == other.callee_managed_dict and
                    self.callee_splice_rev == other.callee_splice_rev and
                    self.waited_for == other.waited_for and
                    self.report == other.report
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('mem', 'md', 'callees', 'callee_big_ints', 'callee_despecialized', 'callee_managed_dict', 'callee_splice_rev', 'waited_for', 'report'))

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
                self.callees,
                self.callee_big_ints,
                self.callee_despecialized,
                self.callee_managed_dict,
                self.callee_splice_rev,
                self.waited_for,
                self.report,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            mem,
            md,
            callees,
            callee_big_ints,
            callee_despecialized,
            callee_managed_dict,
            callee_splice_rev,
            waited_for,
            report,
        ):
            __dc_gen__object_setattr__(self, 'mem', mem)
            __dc_gen__object_setattr__(self, 'md', md)
            __dc_gen__object_setattr__(self, 'callees', callees)
            __dc_gen__object_setattr__(self, 'callee_big_ints', callee_big_ints)
            __dc_gen__object_setattr__(self, 'callee_despecialized', callee_despecialized)
            __dc_gen__object_setattr__(self, 'callee_managed_dict', callee_managed_dict)
            __dc_gen__object_setattr__(self, 'callee_splice_rev', callee_splice_rev)
            __dc_gen__object_setattr__(self, 'waited_for', waited_for)
            __dc_gen__object_setattr__(self, 'report', report)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'mem',
                'md',
                'callees',
                'callee_big_ints',
                'callee_despecialized',
                'callee_managed_dict',
                'callee_splice_rev',
                'waited_for',
                'report',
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
            if (s := __dc_gen__short_repr__(self.report)) is not None:
                parts.append(f"report={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8a5eda4ec86baedb53956d11c166983208c0fa99',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('store', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('miss_store', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'),"
            " (('base_made', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('hin"
            "ted', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('hints_snap', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('pre_snaps', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('began', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, Fa"
            "lse), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.engine', '_CompilePrep'),
    ),
)
def _process_dataclass__8a5eda4ec86baedb53956d11c166983208c0fa99():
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
                    self.store == other.store and
                    self.miss_store == other.miss_store and
                    self.base_made == other.base_made and
                    self.hinted == other.hinted and
                    self.hints_snap == other.hints_snap and
                    self.pre_snaps == other.pre_snaps and
                    self.began == other.began
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('store', 'miss_store', 'base_made', 'hinted', 'hints_snap', 'pre_snaps', 'began'))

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
                self.store,
                self.miss_store,
                self.base_made,
                self.hinted,
                self.hints_snap,
                self.pre_snaps,
                self.began,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            store,
            miss_store,
            base_made,
            hinted,
            hints_snap,
            pre_snaps,
            began,
        ):
            __dc_gen__object_setattr__(self, 'store', store)
            __dc_gen__object_setattr__(self, 'miss_store', miss_store)
            __dc_gen__object_setattr__(self, 'base_made', base_made)
            __dc_gen__object_setattr__(self, 'hinted', hinted)
            __dc_gen__object_setattr__(self, 'hints_snap', hints_snap)
            __dc_gen__object_setattr__(self, 'pre_snaps', pre_snaps)
            __dc_gen__object_setattr__(self, 'began', began)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'store',
                'miss_store',
                'base_made',
                'hinted',
                'hints_snap',
                'pre_snaps',
                'began',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.store)) is not None:
                parts.append(f"store={s}")
            if (s := __dc_gen__short_repr__(self.miss_store)) is not None:
                parts.append(f"miss_store={s}")
            if (s := __dc_gen__short_repr__(self.base_made)) is not None:
                parts.append(f"base_made={s}")
            parts.append(f"hinted={self.hinted!r}")
            if (s := __dc_gen__short_repr__(self.hints_snap)) is not None:
                parts.append(f"hints_snap={s}")
            if (s := __dc_gen__short_repr__(self.pre_snaps)) is not None:
                parts.append(f"pre_snaps={s}")
            parts.append(f"began={self.began!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e57cf223c6b8b88a201aef84f28751b30b7ae04e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('compiled', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('callees', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "callee_big_ints', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('cal"
            "lee_despecialized', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('c"
            "allee_managed_dict', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "callee_splice_rev', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('w"
            "aited_for', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('report', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False)), 'short'), ((False,), ()"
            ", ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.engine', '_ScratchCompileData'),
    ),
)
def _process_dataclass__e57cf223c6b8b88a201aef84f28751b30b7ae04e():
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
                    self.compiled == other.compiled and
                    self.callees == other.callees and
                    self.callee_big_ints == other.callee_big_ints and
                    self.callee_despecialized == other.callee_despecialized and
                    self.callee_managed_dict == other.callee_managed_dict and
                    self.callee_splice_rev == other.callee_splice_rev and
                    self.waited_for == other.waited_for and
                    self.report == other.report
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('compiled', 'callees', 'callee_big_ints', 'callee_despecialized', 'callee_managed_dict', 'callee_splice_rev', 'waited_for', 'report'))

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
                self.compiled,
                self.callees,
                self.callee_big_ints,
                self.callee_despecialized,
                self.callee_managed_dict,
                self.callee_splice_rev,
                self.waited_for,
                self.report,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            compiled,
            callees,
            callee_big_ints,
            callee_despecialized,
            callee_managed_dict,
            callee_splice_rev,
            waited_for,
            report,
        ):
            __dc_gen__object_setattr__(self, 'compiled', compiled)
            __dc_gen__object_setattr__(self, 'callees', callees)
            __dc_gen__object_setattr__(self, 'callee_big_ints', callee_big_ints)
            __dc_gen__object_setattr__(self, 'callee_despecialized', callee_despecialized)
            __dc_gen__object_setattr__(self, 'callee_managed_dict', callee_managed_dict)
            __dc_gen__object_setattr__(self, 'callee_splice_rev', callee_splice_rev)
            __dc_gen__object_setattr__(self, 'waited_for', waited_for)
            __dc_gen__object_setattr__(self, 'report', report)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'compiled',
                'callees',
                'callee_big_ints',
                'callee_despecialized',
                'callee_managed_dict',
                'callee_splice_rev',
                'waited_for',
                'report',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.compiled)) is not None:
                parts.append(f"compiled={s}")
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
            if (s := __dc_gen__short_repr__(self.report)) is not None:
                parts.append(f"report={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7e97560d320fcb1afc9227f61f3cee74b26ac20a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('qualname', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('tier', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kin"
            "d', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('code_bytes', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', False), (('frameless', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('leaves', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'missing', False), (('generic', True, True, None, True, False, None,"
            " False, None), 'instance', 'missing', False), (('op_counts', True, True, None, True, False, None, False, N"
            "one), 'instance', 'missing', False), (('unchecked_int_ops', True, True, None, True, False, None, False, No"
            "ne), 'instance', 'missing', False), (('graph_text', True, True, None, True, False, None, False, None), 'in"
            "stance', 'missing', False), (('changed_passes', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False"
            ",), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.packaging', 'CompileReport'),
    ),
)
def _process_dataclass__7e97560d320fcb1afc9227f61f3cee74b26ac20a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__changed_passes__ = __dc_gen__spec__.fields[10].default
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
                    self.qualname == other.qualname and
                    self.tier == other.tier and
                    self.kind == other.kind and
                    self.code_bytes == other.code_bytes and
                    self.frameless == other.frameless and
                    self.leaves == other.leaves and
                    self.generic == other.generic and
                    self.op_counts == other.op_counts and
                    self.unchecked_int_ops == other.unchecked_int_ops and
                    self.graph_text == other.graph_text and
                    self.changed_passes == other.changed_passes
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('qualname', 'tier', 'kind', 'code_bytes', 'frameless', 'leaves', 'generic', 'op_counts', 'unchecked_int_ops', 'graph_text', 'changed_passes'))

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
                self.qualname,
                self.tier,
                self.kind,
                self.code_bytes,
                self.frameless,
                self.leaves,
                self.generic,
                self.op_counts,
                self.unchecked_int_ops,
                self.graph_text,
                self.changed_passes,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            qualname,
            tier,
            kind,
            code_bytes,
            frameless,
            leaves,
            generic,
            op_counts,
            unchecked_int_ops,
            graph_text,
            changed_passes=__dc_gen__init__default__changed_passes__,
        ):
            __dc_gen__object_setattr__(self, 'qualname', qualname)
            __dc_gen__object_setattr__(self, 'tier', tier)
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'code_bytes', code_bytes)
            __dc_gen__object_setattr__(self, 'frameless', frameless)
            __dc_gen__object_setattr__(self, 'leaves', leaves)
            __dc_gen__object_setattr__(self, 'generic', generic)
            __dc_gen__object_setattr__(self, 'op_counts', op_counts)
            __dc_gen__object_setattr__(self, 'unchecked_int_ops', unchecked_int_ops)
            __dc_gen__object_setattr__(self, 'graph_text', graph_text)
            __dc_gen__object_setattr__(self, 'changed_passes', changed_passes)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'qualname',
                'tier',
                'kind',
                'code_bytes',
                'frameless',
                'leaves',
                'generic',
                'op_counts',
                'unchecked_int_ops',
                'graph_text',
                'changed_passes',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"qualname={self.qualname!r}, "
                f"tier={self.tier!r}, "
                f"kind={self.kind!r}, "
                f"code_bytes={self.code_bytes!r}, "
                f"frameless={self.frameless!r}, "
                f"leaves={self.leaves!r}, "
                f"generic={self.generic!r}, "
                f"op_counts={self.op_counts!r}, "
                f"unchecked_int_ops={self.unchecked_int_ops!r}, "
                f"graph_text={self.graph_text!r}, "
                f"changed_passes={self.changed_passes!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='be686787276cce8f865e9293150f746b9894d85c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('enabled', True, True, None, True, True, None, False, None), 'instance', 'value', False"
            "), (('pre_tier1', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('post_p"
            "ass', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('min_gain', True, T"
            "rue, None, True, True, None, False, None), 'instance', 'value', False), (('entry_cost_framed', True, True,"
            " None, True, True, None, False, None), 'instance', 'value', False), (('entry_cost_observed', True, True, N"
            "one, True, True, None, False, None), 'instance', 'value', False), (('entry_cost_generator', True, True, No"
            "ne, True, True, None, False, None), 'instance', 'value', False), (('entry_cost_frameless', True, True, Non"
            "e, True, True, None, False, None), 'instance', 'value', False), (('entry_cost_unboxed', True, True, None, "
            "True, True, None, False, None), 'instance', 'value', False), (('loop_weight_base', True, True, None, True,"
            " True, None, False, None), 'instance', 'value', False), (('min_frameless_typed_score', True, True, None, T"
            "rue, True, None, False, None), 'instance', 'value', False), (('retain_profile_max_bytecode', True, True, N"
            "one, True, True, None, False, None), 'instance', 'value', False), (('pre_tier1_min_instrs', True, True, No"
            "ne, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False,"
            " False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.profitconfig', 'ProfitabilityConfig'),
    ),
)
def _process_dataclass__be686787276cce8f865e9293150f746b9894d85c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__enabled__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__entry_cost_framed__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__entry_cost_frameless__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__entry_cost_generator__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__entry_cost_observed__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__entry_cost_unboxed__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__loop_weight_base__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__min_frameless_typed_score__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__min_gain__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__post_pass__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__pre_tier1__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__pre_tier1_min_instrs__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__retain_profile_max_bytecode__ = __dc_gen__spec__.fields[11].default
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
                    self.enabled == other.enabled and
                    self.pre_tier1 == other.pre_tier1 and
                    self.post_pass == other.post_pass and
                    self.min_gain == other.min_gain and
                    self.entry_cost_framed == other.entry_cost_framed and
                    self.entry_cost_observed == other.entry_cost_observed and
                    self.entry_cost_generator == other.entry_cost_generator and
                    self.entry_cost_frameless == other.entry_cost_frameless and
                    self.entry_cost_unboxed == other.entry_cost_unboxed and
                    self.loop_weight_base == other.loop_weight_base and
                    self.min_frameless_typed_score == other.min_frameless_typed_score and
                    self.retain_profile_max_bytecode == other.retain_profile_max_bytecode and
                    self.pre_tier1_min_instrs == other.pre_tier1_min_instrs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('enabled', 'pre_tier1', 'post_pass', 'min_gain', 'entry_cost_framed', 'entry_cost_observed', 'entry_cost_generator', 'entry_cost_frameless', 'entry_cost_unboxed', 'loop_weight_base', 'min_frameless_typed_score', 'retain_profile_max_bytecode', 'pre_tier1_min_instrs'))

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
                self.enabled,
                self.pre_tier1,
                self.post_pass,
                self.min_gain,
                self.entry_cost_framed,
                self.entry_cost_observed,
                self.entry_cost_generator,
                self.entry_cost_frameless,
                self.entry_cost_unboxed,
                self.loop_weight_base,
                self.min_frameless_typed_score,
                self.retain_profile_max_bytecode,
                self.pre_tier1_min_instrs,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            enabled=__dc_gen__init__default__enabled__,
            pre_tier1=__dc_gen__init__default__pre_tier1__,
            post_pass=__dc_gen__init__default__post_pass__,
            min_gain=__dc_gen__init__default__min_gain__,
            entry_cost_framed=__dc_gen__init__default__entry_cost_framed__,
            entry_cost_observed=__dc_gen__init__default__entry_cost_observed__,
            entry_cost_generator=__dc_gen__init__default__entry_cost_generator__,
            entry_cost_frameless=__dc_gen__init__default__entry_cost_frameless__,
            entry_cost_unboxed=__dc_gen__init__default__entry_cost_unboxed__,
            loop_weight_base=__dc_gen__init__default__loop_weight_base__,
            min_frameless_typed_score=__dc_gen__init__default__min_frameless_typed_score__,
            retain_profile_max_bytecode=__dc_gen__init__default__retain_profile_max_bytecode__,
            pre_tier1_min_instrs=__dc_gen__init__default__pre_tier1_min_instrs__,
        ):
            __dc_gen__object_setattr__(self, 'enabled', enabled)
            __dc_gen__object_setattr__(self, 'pre_tier1', pre_tier1)
            __dc_gen__object_setattr__(self, 'post_pass', post_pass)
            __dc_gen__object_setattr__(self, 'min_gain', min_gain)
            __dc_gen__object_setattr__(self, 'entry_cost_framed', entry_cost_framed)
            __dc_gen__object_setattr__(self, 'entry_cost_observed', entry_cost_observed)
            __dc_gen__object_setattr__(self, 'entry_cost_generator', entry_cost_generator)
            __dc_gen__object_setattr__(self, 'entry_cost_frameless', entry_cost_frameless)
            __dc_gen__object_setattr__(self, 'entry_cost_unboxed', entry_cost_unboxed)
            __dc_gen__object_setattr__(self, 'loop_weight_base', loop_weight_base)
            __dc_gen__object_setattr__(self, 'min_frameless_typed_score', min_frameless_typed_score)
            __dc_gen__object_setattr__(self, 'retain_profile_max_bytecode', retain_profile_max_bytecode)
            __dc_gen__object_setattr__(self, 'pre_tier1_min_instrs', pre_tier1_min_instrs)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'enabled',
                'pre_tier1',
                'post_pass',
                'min_gain',
                'entry_cost_framed',
                'entry_cost_observed',
                'entry_cost_generator',
                'entry_cost_frameless',
                'entry_cost_unboxed',
                'loop_weight_base',
                'min_frameless_typed_score',
                'retain_profile_max_bytecode',
                'pre_tier1_min_instrs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"enabled={self.enabled!r}, "
                f"pre_tier1={self.pre_tier1!r}, "
                f"post_pass={self.post_pass!r}, "
                f"min_gain={self.min_gain!r}, "
                f"entry_cost_framed={self.entry_cost_framed!r}, "
                f"entry_cost_observed={self.entry_cost_observed!r}, "
                f"entry_cost_generator={self.entry_cost_generator!r}, "
                f"entry_cost_frameless={self.entry_cost_frameless!r}, "
                f"entry_cost_unboxed={self.entry_cost_unboxed!r}, "
                f"loop_weight_base={self.loop_weight_base!r}, "
                f"min_frameless_typed_score={self.min_frameless_typed_score!r}, "
                f"retain_profile_max_bytecode={self.retain_profile_max_bytecode!r}, "
                f"pre_tier1_min_instrs={self.pre_tier1_min_instrs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='36d1f1e859b022aa0a0b2f3ae3aaf9979e4fbb37',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('profitable', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('stage', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "reason', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('score', True"
            ", True, None, True, False, None, False, None), 'instance', 'value', False), (('entry_cost', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'value', False), (('typed_gain', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False), (('penalty_cost', True, True, None, True, False, N"
            "one, False, None), 'instance', 'value', False), (('has_loop', True, True, None, True, False, None, False, "
            "None), 'instance', 'value', False), (('best_loop_score', True, True, None, True, False, None, False, None)"
            ", 'instance', 'value', False), (('frameless', True, True, None, True, False, None, False, None), 'instance"
            "', 'value', False), (('unboxed', True, True, None, True, False, None, False, None), 'instance', 'value', F"
            "alse), (('detail', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False)"
            ", ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.profitconfig', 'ProfitabilityVerdict'),
    ),
)
def _process_dataclass__36d1f1e859b022aa0a0b2f3ae3aaf9979e4fbb37():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__best_loop_score__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__detail__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__entry_cost__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__frameless__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__has_loop__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__penalty_cost__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__score__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__typed_gain__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__unboxed__ = __dc_gen__spec__.fields[10].default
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
                    self.profitable == other.profitable and
                    self.stage == other.stage and
                    self.reason == other.reason and
                    self.score == other.score and
                    self.entry_cost == other.entry_cost and
                    self.typed_gain == other.typed_gain and
                    self.penalty_cost == other.penalty_cost and
                    self.has_loop == other.has_loop and
                    self.best_loop_score == other.best_loop_score and
                    self.frameless == other.frameless and
                    self.unboxed == other.unboxed and
                    self.detail == other.detail
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('profitable', 'stage', 'reason', 'score', 'entry_cost', 'typed_gain', 'penalty_cost', 'has_loop', 'best_loop_score', 'frameless', 'unboxed', 'detail'))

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
                self.profitable,
                self.stage,
                self.reason,
                self.score,
                self.entry_cost,
                self.typed_gain,
                self.penalty_cost,
                self.has_loop,
                self.best_loop_score,
                self.frameless,
                self.unboxed,
                self.detail,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            profitable,
            stage,
            reason,
            score=__dc_gen__init__default__score__,
            entry_cost=__dc_gen__init__default__entry_cost__,
            typed_gain=__dc_gen__init__default__typed_gain__,
            penalty_cost=__dc_gen__init__default__penalty_cost__,
            has_loop=__dc_gen__init__default__has_loop__,
            best_loop_score=__dc_gen__init__default__best_loop_score__,
            frameless=__dc_gen__init__default__frameless__,
            unboxed=__dc_gen__init__default__unboxed__,
            detail=__dc_gen__init__default__detail__,
        ):
            __dc_gen__object_setattr__(self, 'profitable', profitable)
            __dc_gen__object_setattr__(self, 'stage', stage)
            __dc_gen__object_setattr__(self, 'reason', reason)
            __dc_gen__object_setattr__(self, 'score', score)
            __dc_gen__object_setattr__(self, 'entry_cost', entry_cost)
            __dc_gen__object_setattr__(self, 'typed_gain', typed_gain)
            __dc_gen__object_setattr__(self, 'penalty_cost', penalty_cost)
            __dc_gen__object_setattr__(self, 'has_loop', has_loop)
            __dc_gen__object_setattr__(self, 'best_loop_score', best_loop_score)
            __dc_gen__object_setattr__(self, 'frameless', frameless)
            __dc_gen__object_setattr__(self, 'unboxed', unboxed)
            __dc_gen__object_setattr__(self, 'detail', detail)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'profitable',
                'stage',
                'reason',
                'score',
                'entry_cost',
                'typed_gain',
                'penalty_cost',
                'has_loop',
                'best_loop_score',
                'frameless',
                'unboxed',
                'detail',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"profitable={self.profitable!r}, "
                f"stage={self.stage!r}, "
                f"reason={self.reason!r}, "
                f"score={self.score!r}, "
                f"entry_cost={self.entry_cost!r}, "
                f"typed_gain={self.typed_gain!r}, "
                f"penalty_cost={self.penalty_cost!r}, "
                f"has_loop={self.has_loop!r}, "
                f"best_loop_score={self.best_loop_score!r}, "
                f"frameless={self.frameless!r}, "
                f"unboxed={self.unboxed!r}, "
                f"detail={self.detail!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dec7436b17f045bb1c5436d373d48550cf460f41',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('tier', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('settled', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('hinted"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('observed', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'value', False), (('despecialize', True, True, None,"
            " True, False, None, False, None), 'instance', 'value', False), (('big_ints', True, True, None, True, False"
            ", None, False, None), 'instance', 'value', False), (('managed_dict', True, True, None, True, False, None, "
            "False, None), 'instance', 'value', False), (('storms', True, True, None, True, False, None, False, None), "
            "'instance', 'value', False), (('retiers', True, True, None, True, False, None, False, None), 'instance', '"
            "value', False), (('counted', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('quiet', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('use_deps'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False), (('dep_invalidations', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'value', False), (('reprofile', True, True, "
            "None, True, False, None, False, None), 'instance', 'value', False), (('reprofiles', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False), (('instant_reprofiles', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False), (('reprofile_snap', True, True, None, True, False,"
            " None, False, None), 'instance', 'value', False), (('keep_deopt_base', True, True, None, True, False, None"
            ", False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), Fa"
            "lse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.storms', 'Plan'),
    ),
)
def _process_dataclass__dec7436b17f045bb1c5436d373d48550cf460f41():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__big_ints__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__counted__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__dep_invalidations__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__despecialize__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__hinted__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__instant_reprofiles__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__keep_deopt_base__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__managed_dict__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__quiet__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__reprofile__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__reprofile_snap__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__reprofiles__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__retiers__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__settled__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__storms__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__use_deps__ = __dc_gen__spec__.fields[11].default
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
                    self.tier == other.tier and
                    self.settled == other.settled and
                    self.hinted == other.hinted and
                    self.observed == other.observed and
                    self.despecialize == other.despecialize and
                    self.big_ints == other.big_ints and
                    self.managed_dict == other.managed_dict and
                    self.storms == other.storms and
                    self.retiers == other.retiers and
                    self.counted == other.counted and
                    self.quiet == other.quiet and
                    self.use_deps == other.use_deps and
                    self.dep_invalidations == other.dep_invalidations and
                    self.reprofile == other.reprofile and
                    self.reprofiles == other.reprofiles and
                    self.instant_reprofiles == other.instant_reprofiles and
                    self.reprofile_snap == other.reprofile_snap and
                    self.keep_deopt_base == other.keep_deopt_base
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('tier', 'settled', 'hinted', 'observed', 'despecialize', 'big_ints', 'managed_dict', 'storms', 'retiers', 'counted', 'quiet', 'use_deps', 'dep_invalidations', 'reprofile', 'reprofiles', 'instant_reprofiles', 'reprofile_snap', 'keep_deopt_base'))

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
                self.tier,
                self.settled,
                self.hinted,
                self.observed,
                self.despecialize,
                self.big_ints,
                self.managed_dict,
                self.storms,
                self.retiers,
                self.counted,
                self.quiet,
                self.use_deps,
                self.dep_invalidations,
                self.reprofile,
                self.reprofiles,
                self.instant_reprofiles,
                self.reprofile_snap,
                self.keep_deopt_base,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            tier,
            settled=__dc_gen__init__default__settled__,
            hinted=__dc_gen__init__default__hinted__,
            observed=__dc_gen__init__default__observed__,
            despecialize=__dc_gen__init__default__despecialize__,
            big_ints=__dc_gen__init__default__big_ints__,
            managed_dict=__dc_gen__init__default__managed_dict__,
            storms=__dc_gen__init__default__storms__,
            retiers=__dc_gen__init__default__retiers__,
            counted=__dc_gen__init__default__counted__,
            quiet=__dc_gen__init__default__quiet__,
            use_deps=__dc_gen__init__default__use_deps__,
            dep_invalidations=__dc_gen__init__default__dep_invalidations__,
            reprofile=__dc_gen__init__default__reprofile__,
            reprofiles=__dc_gen__init__default__reprofiles__,
            instant_reprofiles=__dc_gen__init__default__instant_reprofiles__,
            reprofile_snap=__dc_gen__init__default__reprofile_snap__,
            keep_deopt_base=__dc_gen__init__default__keep_deopt_base__,
        ):
            __dc_gen__object_setattr__(self, 'tier', tier)
            __dc_gen__object_setattr__(self, 'settled', settled)
            __dc_gen__object_setattr__(self, 'hinted', hinted)
            __dc_gen__object_setattr__(self, 'observed', observed)
            __dc_gen__object_setattr__(self, 'despecialize', despecialize)
            __dc_gen__object_setattr__(self, 'big_ints', big_ints)
            __dc_gen__object_setattr__(self, 'managed_dict', managed_dict)
            __dc_gen__object_setattr__(self, 'storms', storms)
            __dc_gen__object_setattr__(self, 'retiers', retiers)
            __dc_gen__object_setattr__(self, 'counted', counted)
            __dc_gen__object_setattr__(self, 'quiet', quiet)
            __dc_gen__object_setattr__(self, 'use_deps', use_deps)
            __dc_gen__object_setattr__(self, 'dep_invalidations', dep_invalidations)
            __dc_gen__object_setattr__(self, 'reprofile', reprofile)
            __dc_gen__object_setattr__(self, 'reprofiles', reprofiles)
            __dc_gen__object_setattr__(self, 'instant_reprofiles', instant_reprofiles)
            __dc_gen__object_setattr__(self, 'reprofile_snap', reprofile_snap)
            __dc_gen__object_setattr__(self, 'keep_deopt_base', keep_deopt_base)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'tier',
                'settled',
                'hinted',
                'observed',
                'despecialize',
                'big_ints',
                'managed_dict',
                'storms',
                'retiers',
                'counted',
                'quiet',
                'use_deps',
                'dep_invalidations',
                'reprofile',
                'reprofiles',
                'instant_reprofiles',
                'reprofile_snap',
                'keep_deopt_base',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"tier={self.tier!r}, "
                f"settled={self.settled!r}, "
                f"hinted={self.hinted!r}, "
                f"observed={self.observed!r}, "
                f"despecialize={self.despecialize!r}, "
                f"big_ints={self.big_ints!r}, "
                f"managed_dict={self.managed_dict!r}, "
                f"storms={self.storms!r}, "
                f"retiers={self.retiers!r}, "
                f"counted={self.counted!r}, "
                f"quiet={self.quiet!r}, "
                f"use_deps={self.use_deps!r}, "
                f"dep_invalidations={self.dep_invalidations!r}, "
                f"reprofile={self.reprofile!r}, "
                f"reprofiles={self.reprofiles!r}, "
                f"instant_reprofiles={self.instant_reprofiles!r}, "
                f"reprofile_snap={self.reprofile_snap!r}, "
                f"keep_deopt_base={self.keep_deopt_base!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1a4a321c6bd5500ebfcc2d95a2ab62b15db7fabd',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('storm', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('max_storms', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('reti"
            "er_after', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('max_retiers'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False), (('reprofile_for', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('max_reprofiles', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', False), (('max_instant_reprofiles', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'value', False), (('keep_one_in', True, True, None, "
            "True, False, None, False, None), 'instance', 'value', False), (('counted_enough', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False), (('count_for', True, True, None, True, False, None"
            ", False, None), 'instance', 'value', False), (('large_code_bytes', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'value', False), (('max_opt_compiles', True, True, None, True, False, None, False,"
            " None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, Fal"
            "se), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.storms', 'StormPolicy'),
    ),
)
def _process_dataclass__1a4a321c6bd5500ebfcc2d95a2ab62b15db7fabd():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__count_for__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__counted_enough__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__keep_one_in__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__large_code_bytes__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__max_instant_reprofiles__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__max_opt_compiles__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__max_reprofiles__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__max_retiers__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__max_storms__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__reprofile_for__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__retier_after__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__storm__ = __dc_gen__spec__.fields[0].default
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
                    self.storm == other.storm and
                    self.max_storms == other.max_storms and
                    self.retier_after == other.retier_after and
                    self.max_retiers == other.max_retiers and
                    self.reprofile_for == other.reprofile_for and
                    self.max_reprofiles == other.max_reprofiles and
                    self.max_instant_reprofiles == other.max_instant_reprofiles and
                    self.keep_one_in == other.keep_one_in and
                    self.counted_enough == other.counted_enough and
                    self.count_for == other.count_for and
                    self.large_code_bytes == other.large_code_bytes and
                    self.max_opt_compiles == other.max_opt_compiles
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('storm', 'max_storms', 'retier_after', 'max_retiers', 'reprofile_for', 'max_reprofiles', 'max_instant_reprofiles', 'keep_one_in', 'counted_enough', 'count_for', 'large_code_bytes', 'max_opt_compiles'))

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
                self.storm,
                self.max_storms,
                self.retier_after,
                self.max_retiers,
                self.reprofile_for,
                self.max_reprofiles,
                self.max_instant_reprofiles,
                self.keep_one_in,
                self.counted_enough,
                self.count_for,
                self.large_code_bytes,
                self.max_opt_compiles,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            storm=__dc_gen__init__default__storm__,
            max_storms=__dc_gen__init__default__max_storms__,
            retier_after=__dc_gen__init__default__retier_after__,
            max_retiers=__dc_gen__init__default__max_retiers__,
            reprofile_for=__dc_gen__init__default__reprofile_for__,
            max_reprofiles=__dc_gen__init__default__max_reprofiles__,
            max_instant_reprofiles=__dc_gen__init__default__max_instant_reprofiles__,
            keep_one_in=__dc_gen__init__default__keep_one_in__,
            counted_enough=__dc_gen__init__default__counted_enough__,
            count_for=__dc_gen__init__default__count_for__,
            large_code_bytes=__dc_gen__init__default__large_code_bytes__,
            max_opt_compiles=__dc_gen__init__default__max_opt_compiles__,
        ):
            __dc_gen__object_setattr__(self, 'storm', storm)
            __dc_gen__object_setattr__(self, 'max_storms', max_storms)
            __dc_gen__object_setattr__(self, 'retier_after', retier_after)
            __dc_gen__object_setattr__(self, 'max_retiers', max_retiers)
            __dc_gen__object_setattr__(self, 'reprofile_for', reprofile_for)
            __dc_gen__object_setattr__(self, 'max_reprofiles', max_reprofiles)
            __dc_gen__object_setattr__(self, 'max_instant_reprofiles', max_instant_reprofiles)
            __dc_gen__object_setattr__(self, 'keep_one_in', keep_one_in)
            __dc_gen__object_setattr__(self, 'counted_enough', counted_enough)
            __dc_gen__object_setattr__(self, 'count_for', count_for)
            __dc_gen__object_setattr__(self, 'large_code_bytes', large_code_bytes)
            __dc_gen__object_setattr__(self, 'max_opt_compiles', max_opt_compiles)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'storm',
                'max_storms',
                'retier_after',
                'max_retiers',
                'reprofile_for',
                'max_reprofiles',
                'max_instant_reprofiles',
                'keep_one_in',
                'counted_enough',
                'count_for',
                'large_code_bytes',
                'max_opt_compiles',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"storm={self.storm!r}, "
                f"max_storms={self.max_storms!r}, "
                f"retier_after={self.retier_after!r}, "
                f"max_retiers={self.max_retiers!r}, "
                f"reprofile_for={self.reprofile_for!r}, "
                f"max_reprofiles={self.max_reprofiles!r}, "
                f"max_instant_reprofiles={self.max_instant_reprofiles!r}, "
                f"keep_one_in={self.keep_one_in!r}, "
                f"counted_enough={self.counted_enough!r}, "
                f"count_for={self.count_for!r}, "
                f"large_code_bytes={self.large_code_bytes!r}, "
                f"max_opt_compiles={self.max_opt_compiles!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='62591dfb9bf21f9802ae4d5859bc7f730744ed09',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('prev', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('tier', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('stat"
            "e', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('before', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('store', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', 'short'), (('delta_deopts', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False), (('delta_calls', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'missing', False), (('observed', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'missing', False), (('reprofiling', True, True, None, True, False, None, False, N"
            "one), 'instance', 'missing', 'short'), (('despecialize', True, True, None, True, False, None, False, None)"
            ", 'instance', 'missing', 'short'), (('big_ints', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', 'short'), (('int_binary_sites', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', 'short'), (('managed_dict', True, True, None, True, False, None, False, None), 'instance'"
            ", 'missing', 'short'), (('inline_attr_sites', True, True, None, True, False, None, False, None), 'instance"
            "', 'missing', 'short'), (('storms', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False), (('retiers', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('reprofiles', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('inst"
            "ant_reprofiles', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('opt_"
            "compiles', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('quiet', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('use_deps', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('dep_invalidations', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('is_large', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False), (('reprofile_done', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'value', False), (('counts', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'value', 'short'), (('decided', True, True, None, True, False, None, False, None), '"
            "instance', 'factory', 'short'), (('counted', True, True, None, True, False, None, False, None), 'instance'"
            ", 'value', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (F"
            "alse,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.storms', '_ReviewState'),
    ),
)
def _process_dataclass__62591dfb9bf21f9802ae4d5859bc7f730744ed09():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__counted__ = __dc_gen__spec__.fields[26].default
        __dc_gen__init__default__counts__ = __dc_gen__spec__.fields[24].default
        __dc_gen__init__default__is_large__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__reprofile_done__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__factory__decided__ = __dc_gen__spec__.fields[25].default_factory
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
                    self.prev == other.prev and
                    self.tier == other.tier and
                    self.state == other.state and
                    self.before == other.before and
                    self.store == other.store and
                    self.delta_deopts == other.delta_deopts and
                    self.delta_calls == other.delta_calls and
                    self.observed == other.observed and
                    self.reprofiling == other.reprofiling and
                    self.despecialize == other.despecialize and
                    self.big_ints == other.big_ints and
                    self.int_binary_sites == other.int_binary_sites and
                    self.managed_dict == other.managed_dict and
                    self.inline_attr_sites == other.inline_attr_sites and
                    self.storms == other.storms and
                    self.retiers == other.retiers and
                    self.reprofiles == other.reprofiles and
                    self.instant_reprofiles == other.instant_reprofiles and
                    self.opt_compiles == other.opt_compiles and
                    self.quiet == other.quiet and
                    self.use_deps == other.use_deps and
                    self.dep_invalidations == other.dep_invalidations and
                    self.is_large == other.is_large and
                    self.reprofile_done == other.reprofile_done and
                    self.counts == other.counts and
                    self.decided == other.decided and
                    self.counted == other.counted
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            prev,
            tier,
            state,
            before,
            store,
            delta_deopts,
            delta_calls,
            observed,
            reprofiling,
            despecialize,
            big_ints,
            int_binary_sites,
            managed_dict,
            inline_attr_sites,
            storms,
            retiers,
            reprofiles,
            instant_reprofiles,
            opt_compiles,
            quiet,
            use_deps,
            dep_invalidations,
            is_large=__dc_gen__init__default__is_large__,
            reprofile_done=__dc_gen__init__default__reprofile_done__,
            counts=__dc_gen__init__default__counts__,
            decided=__dc_gen__HAS_DEFAULT_FACTORY__,
            counted=__dc_gen__init__default__counted__,
        ):
            self.prev = prev
            self.tier = tier
            self.state = state
            self.before = before
            self.store = store
            self.delta_deopts = delta_deopts
            self.delta_calls = delta_calls
            self.observed = observed
            self.reprofiling = reprofiling
            self.despecialize = despecialize
            self.big_ints = big_ints
            self.int_binary_sites = int_binary_sites
            self.managed_dict = managed_dict
            self.inline_attr_sites = inline_attr_sites
            self.storms = storms
            self.retiers = retiers
            self.reprofiles = reprofiles
            self.instant_reprofiles = instant_reprofiles
            self.opt_compiles = opt_compiles
            self.quiet = quiet
            self.use_deps = use_deps
            self.dep_invalidations = dep_invalidations
            self.is_large = is_large
            self.reprofile_done = reprofile_done
            self.counts = counts
            self.decided = __dc_gen__init__factory__decided__() if decided is __dc_gen__HAS_DEFAULT_FACTORY__ else decided
            self.counted = counted

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'prev',
                'tier',
                'state',
                'before',
                'store',
                'delta_deopts',
                'delta_calls',
                'observed',
                'reprofiling',
                'despecialize',
                'big_ints',
                'int_binary_sites',
                'managed_dict',
                'inline_attr_sites',
                'storms',
                'retiers',
                'reprofiles',
                'instant_reprofiles',
                'opt_compiles',
                'quiet',
                'use_deps',
                'dep_invalidations',
                'is_large',
                'reprofile_done',
                'counts',
                'decided',
                'counted',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.prev)) is not None:
                parts.append(f"prev={s}")
            parts.append(f"tier={self.tier!r}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.before)) is not None:
                parts.append(f"before={s}")
            if (s := __dc_gen__short_repr__(self.store)) is not None:
                parts.append(f"store={s}")
            parts.append(f"delta_deopts={self.delta_deopts!r}")
            parts.append(f"delta_calls={self.delta_calls!r}")
            parts.append(f"observed={self.observed!r}")
            if (s := __dc_gen__short_repr__(self.reprofiling)) is not None:
                parts.append(f"reprofiling={s}")
            if (s := __dc_gen__short_repr__(self.despecialize)) is not None:
                parts.append(f"despecialize={s}")
            if (s := __dc_gen__short_repr__(self.big_ints)) is not None:
                parts.append(f"big_ints={s}")
            if (s := __dc_gen__short_repr__(self.int_binary_sites)) is not None:
                parts.append(f"int_binary_sites={s}")
            if (s := __dc_gen__short_repr__(self.managed_dict)) is not None:
                parts.append(f"managed_dict={s}")
            if (s := __dc_gen__short_repr__(self.inline_attr_sites)) is not None:
                parts.append(f"inline_attr_sites={s}")
            parts.append(f"storms={self.storms!r}")
            parts.append(f"retiers={self.retiers!r}")
            parts.append(f"reprofiles={self.reprofiles!r}")
            parts.append(f"instant_reprofiles={self.instant_reprofiles!r}")
            parts.append(f"opt_compiles={self.opt_compiles!r}")
            if (s := __dc_gen__short_repr__(self.quiet)) is not None:
                parts.append(f"quiet={s}")
            parts.append(f"use_deps={self.use_deps!r}")
            parts.append(f"dep_invalidations={self.dep_invalidations!r}")
            parts.append(f"is_large={self.is_large!r}")
            parts.append(f"reprofile_done={self.reprofile_done!r}")
            if (s := __dc_gen__short_repr__(self.counts)) is not None:
                parts.append(f"counts={s}")
            if (s := __dc_gen__short_repr__(self.decided)) is not None:
                parts.append(f"decided={s}")
            if (s := __dc_gen__short_repr__(self.counted)) is not None:
                parts.append(f"counted={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f96c6bf83005605b09a2f1cfefe899182379bfb8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('sites', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('frame', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('regul"
            "ar_storm', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('big_int_ea"
            "rly', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,)"
            ", (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.storms', '_StormFinding'),
    ),
)
def _process_dataclass__f96c6bf83005605b09a2f1cfefe899182379bfb8():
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
                    self.sites == other.sites and
                    self.frame == other.frame and
                    self.regular_storm == other.regular_storm and
                    self.big_int_early == other.big_int_early
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('sites', 'frame', 'regular_storm', 'big_int_early'))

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
                self.sites,
                self.frame,
                self.regular_storm,
                self.big_int_early,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            sites,
            frame,
            regular_storm,
            big_int_early,
        ):
            __dc_gen__object_setattr__(self, 'sites', sites)
            __dc_gen__object_setattr__(self, 'frame', frame)
            __dc_gen__object_setattr__(self, 'regular_storm', regular_storm)
            __dc_gen__object_setattr__(self, 'big_int_early', big_int_early)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'sites',
                'frame',
                'regular_storm',
                'big_int_early',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"sites={self.sites!r}, "
                f"frame={self.frame!r}, "
                f"regular_storm={self.regular_storm!r}, "
                f"big_int_early={self.big_int_early!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='acdcd6deed9c3d7fe944f33f5337bb7f5cc1f317',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('specula"
            "tes', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('hints', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False), (('records', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False), (('promote_after', True, True, None, True,"
            " False, None, False, None), 'instance', 'missing', False), (('then', True, True, None, True, False, None, "
            "False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, False), ((), (), Fa"
            "lse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.runtime.tiers', 'Tier'),
    ),
)
def _process_dataclass__acdcd6deed9c3d7fe944f33f5337bb7f5cc1f317():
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
                    self.name == other.name and
                    self.kind == other.kind and
                    self.speculates == other.speculates and
                    self.hints == other.hints and
                    self.records == other.records and
                    self.promote_after == other.promote_after and
                    self.then == other.then
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'kind', 'speculates', 'hints', 'records', 'promote_after', 'then'))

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
                self.kind,
                self.speculates,
                self.hints,
                self.records,
                self.promote_after,
                self.then,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            kind,
            speculates,
            hints,
            records,
            promote_after,
            then,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'speculates', speculates)
            __dc_gen__object_setattr__(self, 'hints', hints)
            __dc_gen__object_setattr__(self, 'records', records)
            __dc_gen__object_setattr__(self, 'promote_after', promote_after)
            __dc_gen__object_setattr__(self, 'then', then)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'kind',
                'speculates',
                'hints',
                'records',
                'promote_after',
                'then',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"kind={self.kind!r}, "
                f"speculates={self.speculates!r}, "
                f"hints={self.hints!r}, "
                f"records={self.records!r}, "
                f"promote_after={self.promote_after!r}, "
                f"then={self.then!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
