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
    installer_sha1='36c7d40737ed8570c1789bcde90e8c6c6ccc74c0',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('type', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False"
            "), (('arg', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('s1', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('s2', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', 'short'), (('targets', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('set_none',), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.analysis.cfg', '_Jmp'),
    ),
)
def _process_dataclass__36c7d40737ed8570c1789bcde90e8c6c6ccc74c0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__arg__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__s1__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__s2__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__targets__ = __dc_gen__spec__.fields[4].default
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
                    self.s2 == other.s2 and
                    self.targets == other.targets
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
            targets=__dc_gen__init__default__targets__,
        ):
            self.type = type
            self.arg = arg
            self.s1 = s1
            self.s2 = s2
            self.targets = targets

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
                'targets',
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
            if (s := __dc_gen__short_repr__(self.targets)) is not None:
                parts.append(f"targets={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9dc6f372cb8b573b17147fda09c7fe71cf00903e',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, 'auto', False, False, False, Fal"
            "se, False, False), ((('tmp', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('mem', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('col"
            "d_sites', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('retregs',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('argregs', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('callclobber', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', False), (('use_r', True, True, None, True, False,"
            " None, False, None), 'instance', 'missing', 'short'), (('kill_r', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'missing', 'short'), (('gen_r', True, True, None, True, False, None, False, None), "
            "'instance', 'missing', 'short'), (('in_r', True, True, None, True, False, None, False, None), 'instance', "
            "'missing', 'short'), (('out_r', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "'short'), (('use_w', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), ("
            "('kill_w', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('gen_w', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('in_w', True, True, "
            "None, True, False, None, False, None), 'instance', 'missing', 'short'), (('out_w', True, True, None, True,"
            " False, None, False, None), 'instance', 'missing', 'short'), (('zero_blk', True, True, None, True, False, "
            "None, False, None), 'instance', 'missing', 'short'), (('has_phi', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'missing', 'short'), (('phidef_r', True, True, None, True, False, None, False, None"
            "), 'instance', 'missing', 'short'), (('phidef_w', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'missing', 'short'), (('phiarg_r', True, True, None, True, False, None, False, None), 'instance', '"
            "missing', 'short'), (('phiarg_w', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", 'short'), (('stamp', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'),"
            " (('seen1', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('seen2',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('f_w', True, True, "
            "None, True, False, None, False, None), 'instance', 'missing', 'short'), (('over_state', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', 'short'), (('over_stamp', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', 'short'), (('m2', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'missing', 'short'), (('nlv', True, True, None, True, False, None, False, None), "
            "'instance', 'missing', 'short'), (('rglob', True, True, None, True, False, False, False, None), 'instance'"
            ", 'missing', False), (('freg', True, True, None, True, False, False, False, None), 'instance', 'missing', "
            "False), (('nblk', True, True, None, True, False, 'i32', False, None), 'instance', 'missing', False), (('nw"
            "', True, True, None, True, False, 'i32', False, None), 'instance', 'missing', False), (('nrglob', True, Tr"
            "ue, None, True, False, 'i32', False, None), 'instance', 'missing', False), (('nrsave0', True, True, None, "
            "True, False, 'i32', False, None), 'instance', 'missing', False), (('nrsave1', True, True, None, True, Fals"
            "e, 'i32', False, None), 'instance', 'missing', False), (('has_f', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), Fa"
            "lse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.analysis.live.dense', '_DenseLive'),
    ),
)
def _process_dataclass__9dc6f372cb8b573b17147fda09c7fe71cf00903e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__has_f__ = __dc_gen__spec__.fields[37].default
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
                    self.callclobber == other.callclobber and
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
            callclobber,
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
            self.callclobber = callclobber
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
                'callclobber',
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
            parts.append(f"callclobber={self.callclobber!r}")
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
    installer_sha1='5897e6976cb3011427736bc507342cf2aac5ba2d',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, 'auto', False, False, False, Fal"
            "se, False, False), ((('tmp', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('mem', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('col"
            "d_sites', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('retregs',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('argregs', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('callclobber', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', False), (('use_r', True, True, None, True, False,"
            " None, False, None), 'instance', 'missing', 'short'), (('kill_r', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'missing', 'short'), (('gen_r', True, True, None, True, False, None, False, None), "
            "'instance', 'missing', 'short'), (('in_r', True, True, None, True, False, None, False, None), 'instance', "
            "'missing', 'short'), (('out_r', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "'short'), (('use_s', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), ("
            "('kill_s', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('gen_s', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('out_s', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', 'short'), (('has_phi', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', 'short'), (('phidef_r', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'missing', 'short'), (('phidef_s', True, True, None, True, False, None,"
            " False, None), 'instance', 'missing', 'short'), (('phiarg_r', True, True, None, True, False, None, False, "
            "None), 'instance', 'missing', 'short'), (('phiarg_s', True, True, None, True, False, None, False, None), '"
            "instance', 'missing', 'short'), (('stamp', True, True, None, True, False, None, False, None), 'instance', "
            "'missing', 'short'), (('seen1', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "'short'), (('seen2', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), ("
            "('f_set', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('over_stat"
            "e', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('over_stamp', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('m2', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', 'short'), (('nlv', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', 'short'), (('rglob', True, True, None, True, False, False, Fa"
            "lse, None), 'instance', 'missing', False), (('freg', True, True, None, True, False, False, False, None), '"
            "instance', 'missing', False), (('nblk', True, True, None, True, False, 'i32', False, None), 'instance', 'm"
            "issing', False), (('nrglob', True, True, None, True, False, 'i32', False, None), 'instance', 'missing', Fa"
            "lse), (('nrsave0', True, True, None, True, False, 'i32', False, None), 'instance', 'missing', False), (('n"
            "rsave1', True, True, None, True, False, 'i32', False, None), 'instance', 'missing', False), (('has_f', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set"
            "_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.analysis.live.sparse', '_SparseLive'),
    ),
)
def _process_dataclass__5897e6976cb3011427736bc507342cf2aac5ba2d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__has_f__ = __dc_gen__spec__.fields[34].default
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
                    self.callclobber == other.callclobber and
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
            callclobber,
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
            self.callclobber = callclobber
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
                'callclobber',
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
            parts.append(f"callclobber={self.callclobber!r}")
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
    installer_sha1='cedb313497b59e088f932d8cc937f7237039298f',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, None, False, False, False, False"
            ", False, False), ((('r', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('b', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('up', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('set_"
            "none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.analysis.ssa', '_Name'),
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
    installer_sha1='8830383aab5971911bd20d627e19b0399e1d3792',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('nmem', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ", (('zflag', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('lflag', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('ad"
            "d',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.arch.amd64.types', 'Amd64Op'),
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
    installer_sha1='de5b888ccf416d0bbf002a4a1828340e10c4c3fc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('is_store', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('r1',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('r2', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False), (('base', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', False), (('off', True, True, None, True, False, None, False, "
            "None), 'instance', 'missing', False), (('size', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'value', False), (('signed_word', True, True, None, True, False, None, False, None), 'instance', 'val"
            "ue', False), (('is_slot', True, True, None, True, False, None, False, None), 'instance', 'value', False), "
            "(('is_spill', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.arch.arm64.pair', 'MemPair'),
    ),
)
def _process_dataclass__de5b888ccf416d0bbf002a4a1828340e10c4c3fc():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__is_slot__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__is_spill__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__signed_word__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__size__ = __dc_gen__spec__.fields[6].default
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
                    self.size == other.size and
                    self.signed_word == other.signed_word and
                    self.is_slot == other.is_slot and
                    self.is_spill == other.is_spill
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('is_store', 'cls', 'r1', 'r2', 'base', 'off', 'size', 'signed_word', 'is_slot', 'is_spill'))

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
                self.size,
                self.signed_word,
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
            size=__dc_gen__init__default__size__,
            signed_word=__dc_gen__init__default__signed_word__,
            is_slot=__dc_gen__init__default__is_slot__,
            is_spill=__dc_gen__init__default__is_spill__,
        ):
            __dc_gen__object_setattr__(self, 'is_store', is_store)
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'r1', r1)
            __dc_gen__object_setattr__(self, 'r2', r2)
            __dc_gen__object_setattr__(self, 'base', base)
            __dc_gen__object_setattr__(self, 'off', off)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'signed_word', signed_word)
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
                'size',
                'signed_word',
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
                f"size={self.size!r}, "
                f"signed_word={self.signed_word!r}, "
                f"is_slot={self.is_slot!r}, "
                f"is_spill={self.is_spill!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5ac1e5225af4e1b16a76f647e40eb12fe457c0fe',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('is_sub', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('rd', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('rn', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', False), (('rm', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'missing', False), (('ra', True, True, None, True, False, None, False, None)"
            ", 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False),"
            " (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.arch.arm64.pair', 'MulAcc'),
    ),
)
def _process_dataclass__5ac1e5225af4e1b16a76f647e40eb12fe457c0fe():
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
                    self.is_sub == other.is_sub and
                    self.cls == other.cls and
                    self.rd == other.rd and
                    self.rn == other.rn and
                    self.rm == other.rm and
                    self.ra == other.ra
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('is_sub', 'cls', 'rd', 'rn', 'rm', 'ra'))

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
                self.is_sub,
                self.cls,
                self.rd,
                self.rn,
                self.rm,
                self.ra,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            is_sub,
            cls,
            rd,
            rn,
            rm,
            ra,
        ):
            __dc_gen__object_setattr__(self, 'is_sub', is_sub)
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'rd', rd)
            __dc_gen__object_setattr__(self, 'rn', rn)
            __dc_gen__object_setattr__(self, 'rm', rm)
            __dc_gen__object_setattr__(self, 'ra', ra)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'is_sub',
                'cls',
                'rd',
                'rn',
                'rm',
                'ra',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"is_sub={self.is_sub!r}, "
                f"cls={self.cls!r}, "
                f"rd={self.rd!r}, "
                f"rn={self.rn!r}, "
                f"rm={self.rm!r}, "
                f"ra={self.ra!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8325fba554f6ed54391bab0498cd5a9048090a3a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('imm', True, True, None, True, False, None, False, None), 'instance', 'value', False),"
            "), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.arch.rv64.targ', 'Rv64Op'),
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
    installer_sha1='918801433038adc7d5f4e64aa2b8457dc22a6aeb',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('n', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.qbe.emit.text', 'Asmbits'),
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
    installer_sha1='c67fb83f9871f09a1880515c0fa5c5d87083e068',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('tid', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('is_ret', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('handl"
            "er', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('handler_indirect"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ctx', True, True, "
            "None, True, False, None, False, None), 'instance', 'missing', False), (('ctx_indirect', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False), (('sparse_regs', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'value', False), (('uses_fpr', True, True, None, True, False, None, "
            "False, None), 'instance', 'value', False), (('live_regs', True, True, None, True, False, None, False, None"
            "), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, Fal"
            "se), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.emit.text', 'ColdTramp'),
    ),
)
def _process_dataclass__c67fb83f9871f09a1880515c0fa5c5d87083e068():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__live_regs__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__sparse_regs__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__uses_fpr__ = __dc_gen__spec__.fields[7].default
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
                    self.sparse_regs == other.sparse_regs and
                    self.uses_fpr == other.uses_fpr and
                    self.live_regs == other.live_regs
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
            sparse_regs=__dc_gen__init__default__sparse_regs__,
            uses_fpr=__dc_gen__init__default__uses_fpr__,
            live_regs=__dc_gen__init__default__live_regs__,
        ):
            self.tid = tid
            self.is_ret = is_ret
            self.handler = handler
            self.handler_indirect = handler_indirect
            self.ctx = ctx
            self.ctx_indirect = ctx_indirect
            self.sparse_regs = sparse_regs
            self.uses_fpr = uses_fpr
            self.live_regs = live_regs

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
                'sparse_regs',
                'uses_fpr',
                'live_regs',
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
                f"sparse_regs={self.sparse_regs!r}, "
                f"uses_fpr={self.uses_fpr!r}, "
                f"live_regs={self.live_regs!r}"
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
        ('paal.qbe.frontend.il', 'Agg'),
        ('paal.qbe.frontend.il', 'EnvParam'),
        ('paal.qbe.frontend.il', 'Temp'),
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
    installer_sha1='0199610d6e182189e16ec46e8e6e510d3c3024d0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('value', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Arg'),
    ),
)
def _process_dataclass__0199610d6e182189e16ec46e8e6e510d3c3024d0():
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
                    self.value == other.value
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'value'))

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
                self.value,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            value,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'value', value)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'value',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"value={self.value!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0859fecc05a369e80145e96c0a919a05a401276f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('src', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('dst', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('size', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, F"
            "alse), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Blit'),
    ),
)
def _process_dataclass__0859fecc05a369e80145e96c0a919a05a401276f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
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
                    self.src == other.src and
                    self.dst == other.dst and
                    self.size == other.size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'src', 'dst', 'size'))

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
                self.src,
                self.dst,
                self.size,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            src,
            dst,
            size,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'src', src)
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'size', size)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'src',
                'dst',
                'size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"src={self.src!r}, "
                f"dst={self.dst!r}, "
                f"size={self.size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='93c0cfc25c65df079230040a214061e4583ae954',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('fn', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('args', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('dst', True, True, None, True"
            ", False, None, True, None), 'instance', 'value', False), (('cc', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((('dst', 'dst', "
            "(('__dc_gen__inline__dst__name__', 'name', 'None'), ('__dc_gen__inline__dst__cls__', 'cls', 'None')), ('ds"
            "t', (('name', False, '__dc_gen__inline__dst__name__', None), ('cls', False, '__dc_gen__inline__dst__cls__'"
            ", None)), None), ('__dc_gen__has_inline__dst__', '__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__"
            "cls__'), (('__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__cls__'), '__dc_gen__has_inline__dst__'"
            "), None, True, '__dc_gen__has_inline__dst__', True),), ('loc', 'fn', 'args', '__dc_gen__has_inline__dst__'"
            ", '__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__cls__', 'cc'), False, False), (), (False,), (Fa"
            "lse,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Call'),
    ),
)
def _process_dataclass__93c0cfc25c65df079230040a214061e4583ae954():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__args__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__cc__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__dst__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
        __dc_gen__inline__cls__dst__ = __dc_gen__ctx__['paal.utils.dataclasses.inline.planning.InlinePlans']['dst'].cls_locals['dst']
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__TypeError__ = __dc_gen__globals__['__dc_gen__TypeError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__property__ = __dc_gen__globals__['__dc_gen__property__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__type__ = __dc_gen__globals__['__dc_gen__type__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.fn == other.fn and
                    self.args == other.args and
                    self.__dc_gen__has_inline__dst__ == other.__dc_gen__has_inline__dst__ and
                    self.__dc_gen__inline__dst__name__ == other.__dc_gen__inline__dst__name__ and
                    self.__dc_gen__inline__dst__cls__ == other.__dc_gen__inline__dst__cls__ and
                    self.cc == other.cc
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'fn', 'args', 'dst', 'cc', '__dc_gen__has_inline__dst__', '__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__cls__'))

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
                self.fn,
                self.args,
                ((self.__dc_gen__inline__dst__name__, self.__dc_gen__inline__dst__cls__) if self.__dc_gen__has_inline__dst__ else None),
                self.cc,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            fn,
            args=__dc_gen__init__default__args__,
            dst=__dc_gen__init__default__dst__,
            cc=__dc_gen__init__default__cc__,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'fn', fn)
            __dc_gen__object_setattr__(self, 'args', args)
            if dst is None:
                __dc_gen__object_setattr__(self, '__dc_gen__has_inline__dst__', False)
                __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__name__', None)
                __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__cls__', None)
            else:
                if __dc_gen__type__(dst) is not __dc_gen__inline__cls__dst__:
                    raise __dc_gen__TypeError__(f"expected {__dc_gen__inline__cls__dst__.__qualname__} or None, got {__dc_gen__type__(dst).__qualname__}")
                __dc_gen__object_setattr__(self, '__dc_gen__has_inline__dst__', True)
                __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__name__', dst.name)
                __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__cls__', dst.cls)
            __dc_gen__object_setattr__(self, 'cc', cc)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'fn',
                'args',
                'dst',
                'cc',
            ),
            return_type=None,
        )

        def __dc_gen__property__dst__():
            @__dc_gen__property__
            def dst(self):
                if not self.__dc_gen__has_inline__dst__:
                    return None
                return __dc_gen__inline__cls__dst__(
                    self.__dc_gen__inline__dst__name__,
                    self.__dc_gen__inline__dst__cls__,
                )

            return dst

        __dc_gen__set_cls_attr__(__class__, 'dst', __dc_gen__property__dst__(), 'replace', set_qualname=True)

        def __getstate__(self):
            return (
                self.loc,
                self.fn,
                self.args,
                self.__dc_gen__has_inline__dst__,
                self.__dc_gen__inline__dst__name__,
                self.__dc_gen__inline__dst__cls__,
                self.cc,
            )

        __dc_gen__set_cls_attr__(__class__, '__getstate__', __getstate__, 'skip', set_qualname=True)

        def __setstate__(
            self,
            state,
        ):
            __dc_gen__object_setattr__(self, 'loc', state[0])
            __dc_gen__object_setattr__(self, 'fn', state[1])
            __dc_gen__object_setattr__(self, 'args', state[2])
            __dc_gen__object_setattr__(self, '__dc_gen__has_inline__dst__', state[3])
            __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__name__', state[4])
            __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__cls__', state[5])
            __dc_gen__object_setattr__(self, 'cc', state[6])

        __dc_gen__set_cls_attr__(__class__, '__setstate__', __setstate__, 'skip', set_qualname=True)

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"fn={self.fn!r}, "
                f"args={self.args!r}, "
                f"dst={self.dst!r}, "
                f"cc={self.cc!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0dd62d4514b654e656638f9cf333a6e0ee9afd3a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('site_id', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('handler"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ctx', True, True, "
            "None, True, False, None, False, None), 'instance', 'missing', False), (('vals', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'value', False), (('is_ret', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'value', False), (('dst', True, True, None, True, False, None, True, None), 'instan"
            "ce', 'value', False), (('sparse_regs', True, True, None, True, False, None, False, None), 'instance', 'val"
            "ue', False)), False), ((False,), (), ('add',), (False, False), ((('dst', 'dst', (('__dc_gen__inline__dst__"
            "name__', 'name', 'None'), ('__dc_gen__inline__dst__cls__', 'cls', 'None')), ('dst', (('name', False, '__dc"
            "_gen__inline__dst__name__', None), ('cls', False, '__dc_gen__inline__dst__cls__', None)), None), ('__dc_ge"
            "n__has_inline__dst__', '__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__cls__'), (('__dc_gen__inli"
            "ne__dst__name__', '__dc_gen__inline__dst__cls__'), '__dc_gen__has_inline__dst__'), None, True, '__dc_gen__"
            "has_inline__dst__', True),), ('loc', 'site_id', 'handler', 'ctx', 'vals', 'is_ret', '__dc_gen__has_inline_"
            "_dst__', '__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__cls__', 'sparse_regs'), False, False), ("
            "), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'ColdMap'),
    ),
)
def _process_dataclass__0dd62d4514b654e656638f9cf333a6e0ee9afd3a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__dst__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__is_ret__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__sparse_regs__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__vals__ = __dc_gen__spec__.fields[4].default
        __dc_gen__inline__cls__dst__ = __dc_gen__ctx__['paal.utils.dataclasses.inline.planning.InlinePlans']['dst'].cls_locals['dst']
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__TypeError__ = __dc_gen__globals__['__dc_gen__TypeError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__property__ = __dc_gen__globals__['__dc_gen__property__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__type__ = __dc_gen__globals__['__dc_gen__type__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.site_id == other.site_id and
                    self.handler == other.handler and
                    self.ctx == other.ctx and
                    self.vals == other.vals and
                    self.is_ret == other.is_ret and
                    self.__dc_gen__has_inline__dst__ == other.__dc_gen__has_inline__dst__ and
                    self.__dc_gen__inline__dst__name__ == other.__dc_gen__inline__dst__name__ and
                    self.__dc_gen__inline__dst__cls__ == other.__dc_gen__inline__dst__cls__ and
                    self.sparse_regs == other.sparse_regs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'site_id', 'handler', 'ctx', 'vals', 'is_ret', 'dst', 'sparse_regs', '__dc_gen__has_inline__dst__', '__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__cls__'))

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
                self.site_id,
                self.handler,
                self.ctx,
                self.vals,
                self.is_ret,
                ((self.__dc_gen__inline__dst__name__, self.__dc_gen__inline__dst__cls__) if self.__dc_gen__has_inline__dst__ else None),
                self.sparse_regs,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            site_id,
            handler,
            ctx,
            vals=__dc_gen__init__default__vals__,
            is_ret=__dc_gen__init__default__is_ret__,
            dst=__dc_gen__init__default__dst__,
            sparse_regs=__dc_gen__init__default__sparse_regs__,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'site_id', site_id)
            __dc_gen__object_setattr__(self, 'handler', handler)
            __dc_gen__object_setattr__(self, 'ctx', ctx)
            __dc_gen__object_setattr__(self, 'vals', vals)
            __dc_gen__object_setattr__(self, 'is_ret', is_ret)
            if dst is None:
                __dc_gen__object_setattr__(self, '__dc_gen__has_inline__dst__', False)
                __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__name__', None)
                __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__cls__', None)
            else:
                if __dc_gen__type__(dst) is not __dc_gen__inline__cls__dst__:
                    raise __dc_gen__TypeError__(f"expected {__dc_gen__inline__cls__dst__.__qualname__} or None, got {__dc_gen__type__(dst).__qualname__}")
                __dc_gen__object_setattr__(self, '__dc_gen__has_inline__dst__', True)
                __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__name__', dst.name)
                __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__cls__', dst.cls)
            __dc_gen__object_setattr__(self, 'sparse_regs', sparse_regs)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'site_id',
                'handler',
                'ctx',
                'vals',
                'is_ret',
                'dst',
                'sparse_regs',
            ),
            return_type=None,
        )

        def __dc_gen__property__dst__():
            @__dc_gen__property__
            def dst(self):
                if not self.__dc_gen__has_inline__dst__:
                    return None
                return __dc_gen__inline__cls__dst__(
                    self.__dc_gen__inline__dst__name__,
                    self.__dc_gen__inline__dst__cls__,
                )

            return dst

        __dc_gen__set_cls_attr__(__class__, 'dst', __dc_gen__property__dst__(), 'replace', set_qualname=True)

        def __getstate__(self):
            return (
                self.loc,
                self.site_id,
                self.handler,
                self.ctx,
                self.vals,
                self.is_ret,
                self.__dc_gen__has_inline__dst__,
                self.__dc_gen__inline__dst__name__,
                self.__dc_gen__inline__dst__cls__,
                self.sparse_regs,
            )

        __dc_gen__set_cls_attr__(__class__, '__getstate__', __getstate__, 'skip', set_qualname=True)

        def __setstate__(
            self,
            state,
        ):
            __dc_gen__object_setattr__(self, 'loc', state[0])
            __dc_gen__object_setattr__(self, 'site_id', state[1])
            __dc_gen__object_setattr__(self, 'handler', state[2])
            __dc_gen__object_setattr__(self, 'ctx', state[3])
            __dc_gen__object_setattr__(self, 'vals', state[4])
            __dc_gen__object_setattr__(self, 'is_ret', state[5])
            __dc_gen__object_setattr__(self, '__dc_gen__has_inline__dst__', state[6])
            __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__name__', state[7])
            __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__cls__', state[8])
            __dc_gen__object_setattr__(self, 'sparse_regs', state[9])

        __dc_gen__set_cls_attr__(__class__, '__setstate__', __setstate__, 'skip', set_qualname=True)

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"site_id={self.site_id!r}, "
                f"handler={self.handler!r}, "
                f"ctx={self.ctx!r}, "
                f"vals={self.vals!r}, "
                f"is_ret={self.is_ret!r}, "
                f"dst={self.dst!r}, "
                f"sparse_regs={self.sparse_regs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b8979294dde40b8f8c645ea14cced7106d371809',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('ref', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('indirect', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ("
            "(False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'ColdTarget'),
    ),
)
def _process_dataclass__b8979294dde40b8f8c645ea14cced7106d371809():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__indirect__ = __dc_gen__spec__.fields[1].default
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
                    self.indirect == other.indirect
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ref', 'indirect'))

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
                self.indirect,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ref,
            indirect=__dc_gen__init__default__indirect__,
        ):
            __dc_gen__object_setattr__(self, 'ref', ref)
            __dc_gen__object_setattr__(self, 'indirect', indirect)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ref',
                'indirect',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ref={self.ref!r}, "
                f"indirect={self.indirect!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='49190c5cd610c4726515b05e2ff33fbc18fc0f5c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('text', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Comment'),
    ),
)
def _process_dataclass__49190c5cd610c4726515b05e2ff33fbc18fc0f5c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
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

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'text'))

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
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'text', text)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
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
    installer_sha1='87cc2c71f497f80d588585ab72e7bcf3412abca0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('align', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', False), (('linkage', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False,"
            " False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'DataBegin'),
    ),
)
def _process_dataclass__87cc2c71f497f80d588585ab72e7bcf3412abca0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__align__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__linkage__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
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
                    self.align == other.align and
                    self.linkage == other.linkage
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'name', 'align', 'linkage'))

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
                self.align,
                self.linkage,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            align=__dc_gen__init__default__align__,
            linkage=__dc_gen__init__default__linkage__,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'align', align)
            __dc_gen__object_setattr__(self, 'linkage', linkage)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'name',
                'align',
                'linkage',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"align={self.align!r}, "
                f"linkage={self.linkage!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3af88691405c16a238c63c6dd5517bd8ed89e026',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            "), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'DataEnd'),
        ('paal.qbe.frontend.il', 'FuncEnd'),
        ('paal.qbe.frontend.il', 'Hlt'),
        ('paal.qbe.frontend.il', 'Record'),
    ),
)
def _process_dataclass__3af88691405c16a238c63c6dd5517bd8ed89e026():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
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
                return True
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc',))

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
            return hash(())

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return f"{self.__class__.__qualname__}()"

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f57476fa1dea3abd40ab838b2e4642a5e0ef7fdb',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('value', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('"
            "add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'DataItem'),
    ),
)
def _process_dataclass__f57476fa1dea3abd40ab838b2e4642a5e0ef7fdb():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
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
                    self.size == other.size and
                    self.value == other.value
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'size', 'value'))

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
                self.size,
                self.value,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            size,
            value,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'value', value)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'size',
                'value',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"size={self.size!r}, "
                f"value={self.value!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='af9fc6194951896c8ad47021b839a5fc571cdcbd',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'DbgFile'),
        ('paal.qbe.frontend.il', 'Label'),
    ),
)
def _process_dataclass__af9fc6194951896c8ad47021b839a5fc571cdcbd():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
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

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'name'))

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
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'name', name)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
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
    installer_sha1='d20845d97ef1ff307a6f537bab02b936301a88f9',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False"
            "), (('line', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('col', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('ad"
            "d',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'DbgLoc'),
    ),
)
def _process_dataclass__d20845d97ef1ff307a6f537bab02b936301a88f9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__col__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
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
                    self.line == other.line and
                    self.col == other.col
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'line', 'col'))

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
                self.line,
                self.col,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            line,
            col=__dc_gen__init__default__col__,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'line', line)
            __dc_gen__object_setattr__(self, 'col', col)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'line',
                'col',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"line={self.line!r}, "
                f"col={self.col!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ed5b095be68f979d3dc7f08a691fadeb7313fa8e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Def'),
    ),
)
def _process_dataclass__ed5b095be68f979d3dc7f08a691fadeb7313fa8e():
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
                    self.cls == other.cls
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'cls'))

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
                self.cls,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            cls,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'cls', cls)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'cls',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"cls={self.cls!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a0b07b52413a799c3f513539d2d7c369095b1880',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), ("
            "None,), (None,)))"
        ),
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Double'),
        ('paal.qbe.frontend.il', 'EnvArg'),
        ('paal.qbe.frontend.il', 'Int'),
        ('paal.qbe.frontend.il', 'Single'),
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
    installer_sha1='23a2e0e989841b576190a0e32189e18c5cfdc6b9',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False"
            "), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ret', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', False), (('params', True, True, None"
            ", True, False, None, False, None), 'instance', 'value', False), (('vararg', True, True, None, True, False,"
            " None, False, None), 'instance', 'value', False), (('linkage', True, True, None, True, False, None, False,"
            " None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, Fal"
            "se), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'FuncBegin'),
    ),
)
def _process_dataclass__23a2e0e989841b576190a0e32189e18c5cfdc6b9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__linkage__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__params__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__ret__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__vararg__ = __dc_gen__spec__.fields[4].default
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
                    self.ret == other.ret and
                    self.params == other.params and
                    self.vararg == other.vararg and
                    self.linkage == other.linkage
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'name', 'ret', 'params', 'vararg', 'linkage'))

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
                self.ret,
                self.params,
                self.vararg,
                self.linkage,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            ret=__dc_gen__init__default__ret__,
            params=__dc_gen__init__default__params__,
            vararg=__dc_gen__init__default__vararg__,
            linkage=__dc_gen__init__default__linkage__,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'ret', ret)
            __dc_gen__object_setattr__(self, 'params', params)
            __dc_gen__object_setattr__(self, 'vararg', vararg)
            __dc_gen__object_setattr__(self, 'linkage', linkage)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'name',
                'ret',
                'params',
                'vararg',
                'linkage',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"ret={self.ret!r}, "
                f"params={self.params!r}, "
                f"vararg={self.vararg!r}, "
                f"linkage={self.linkage!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f78456ba99c8c2b54bf6d65998637566a24aabed',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('extern', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('thread"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Global'),
    ),
)
def _process_dataclass__f78456ba99c8c2b54bf6d65998637566a24aabed():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__extern__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__thread__ = __dc_gen__spec__.fields[2].default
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
                    self.extern == other.extern and
                    self.thread == other.thread
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'extern', 'thread'))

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
                self.extern,
                self.thread,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            extern=__dc_gen__init__default__extern__,
            thread=__dc_gen__init__default__thread__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'extern', extern)
            __dc_gen__object_setattr__(self, 'thread', thread)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'extern',
                'thread',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"extern={self.extern!r}, "
                f"thread={self.thread!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='056f2e6325ed239c16623850669ac7aa804ecac2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('op', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('args', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('dst', True, True, None, True"
            ", False, None, True, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False),"
            " ((('dst', 'dst', (('__dc_gen__inline__dst__name__', 'name', 'None'), ('__dc_gen__inline__dst__cls__', 'cl"
            "s', 'None')), ('dst', (('name', False, '__dc_gen__inline__dst__name__', None), ('cls', False, '__dc_gen__i"
            "nline__dst__cls__', None)), None), ('__dc_gen__has_inline__dst__', '__dc_gen__inline__dst__name__', '__dc_"
            "gen__inline__dst__cls__'), (('__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__cls__'), '__dc_gen__"
            "has_inline__dst__'), None, True, '__dc_gen__has_inline__dst__', True),), ('loc', 'op', 'args', '__dc_gen__"
            "has_inline__dst__', '__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__cls__'), False, False), (), ("
            "False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Ins'),
    ),
)
def _process_dataclass__056f2e6325ed239c16623850669ac7aa804ecac2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__args__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__dst__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
        __dc_gen__inline__cls__dst__ = __dc_gen__ctx__['paal.utils.dataclasses.inline.planning.InlinePlans']['dst'].cls_locals['dst']
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__TypeError__ = __dc_gen__globals__['__dc_gen__TypeError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__property__ = __dc_gen__globals__['__dc_gen__property__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__type__ = __dc_gen__globals__['__dc_gen__type__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.op == other.op and
                    self.args == other.args and
                    self.__dc_gen__has_inline__dst__ == other.__dc_gen__has_inline__dst__ and
                    self.__dc_gen__inline__dst__name__ == other.__dc_gen__inline__dst__name__ and
                    self.__dc_gen__inline__dst__cls__ == other.__dc_gen__inline__dst__cls__
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'op', 'args', 'dst', '__dc_gen__has_inline__dst__', '__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__cls__'))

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
                self.op,
                self.args,
                ((self.__dc_gen__inline__dst__name__, self.__dc_gen__inline__dst__cls__) if self.__dc_gen__has_inline__dst__ else None),
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            op,
            args=__dc_gen__init__default__args__,
            dst=__dc_gen__init__default__dst__,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'op', op)
            __dc_gen__object_setattr__(self, 'args', args)
            if dst is None:
                __dc_gen__object_setattr__(self, '__dc_gen__has_inline__dst__', False)
                __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__name__', None)
                __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__cls__', None)
            else:
                if __dc_gen__type__(dst) is not __dc_gen__inline__cls__dst__:
                    raise __dc_gen__TypeError__(f"expected {__dc_gen__inline__cls__dst__.__qualname__} or None, got {__dc_gen__type__(dst).__qualname__}")
                __dc_gen__object_setattr__(self, '__dc_gen__has_inline__dst__', True)
                __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__name__', dst.name)
                __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__cls__', dst.cls)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'op',
                'args',
                'dst',
            ),
            return_type=None,
        )

        def __dc_gen__property__dst__():
            @__dc_gen__property__
            def dst(self):
                if not self.__dc_gen__has_inline__dst__:
                    return None
                return __dc_gen__inline__cls__dst__(
                    self.__dc_gen__inline__dst__name__,
                    self.__dc_gen__inline__dst__cls__,
                )

            return dst

        __dc_gen__set_cls_attr__(__class__, 'dst', __dc_gen__property__dst__(), 'replace', set_qualname=True)

        def __getstate__(self):
            return (
                self.loc,
                self.op,
                self.args,
                self.__dc_gen__has_inline__dst__,
                self.__dc_gen__inline__dst__name__,
                self.__dc_gen__inline__dst__cls__,
            )

        __dc_gen__set_cls_attr__(__class__, '__getstate__', __getstate__, 'skip', set_qualname=True)

        def __setstate__(
            self,
            state,
        ):
            __dc_gen__object_setattr__(self, 'loc', state[0])
            __dc_gen__object_setattr__(self, 'op', state[1])
            __dc_gen__object_setattr__(self, 'args', state[2])
            __dc_gen__object_setattr__(self, '__dc_gen__has_inline__dst__', state[3])
            __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__name__', state[4])
            __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__cls__', state[5])

        __dc_gen__set_cls_attr__(__class__, '__setstate__', __setstate__, 'skip', set_qualname=True)

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"op={self.op!r}, "
                f"args={self.args!r}, "
                f"dst={self.dst!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ea341a1c32ea2e74ef97c727b6c6785fddd679c1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('target', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Jmp'),
    ),
)
def _process_dataclass__ea341a1c32ea2e74ef97c727b6c6785fddd679c1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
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
                    self.target == other.target
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'target'))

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
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            target,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'target', target)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'target',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"target={self.target!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='47cdeca69ca182d07a1ffef4e93880429fc30d09',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('index', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('targets',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (),"
            " ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'JmpTab'),
    ),
)
def _process_dataclass__47cdeca69ca182d07a1ffef4e93880429fc30d09():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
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
                    self.index == other.index and
                    self.targets == other.targets
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'index', 'targets'))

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
                self.targets,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            index,
            targets,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'index', index)
            __dc_gen__object_setattr__(self, 'targets', targets)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'index',
                'targets',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"index={self.index!r}, "
                f"targets={self.targets!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7bc0a961065bd5c3971ee5512ededbf770c0a91d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('cond', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('if_true', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('if_false', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), "
            "(False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Jnz'),
    ),
)
def _process_dataclass__7bc0a961065bd5c3971ee5512ededbf770c0a91d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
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
                    self.cond == other.cond and
                    self.if_true == other.if_true and
                    self.if_false == other.if_false
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'cond', 'if_true', 'if_false'))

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
                self.if_true,
                self.if_false,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cond,
            if_true,
            if_false,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'cond', cond)
            __dc_gen__object_setattr__(self, 'if_true', if_true)
            __dc_gen__object_setattr__(self, 'if_false', if_false)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'cond',
                'if_true',
                'if_false',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cond={self.cond!r}, "
                f"if_true={self.if_true!r}, "
                f"if_false={self.if_false!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6bdb3c4f709459f46fac3a9e4aed01ff31d945ab',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('export', True, True, None, True, False, None, False, None), 'instance', 'value', Fal"
            "se), (('thread', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('common"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('section', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False), (('section_flags', True, True, None,"
            " True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, F"
            "alse), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Linkage'),
    ),
)
def _process_dataclass__6bdb3c4f709459f46fac3a9e4aed01ff31d945ab():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__common__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__export__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__section__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__section_flags__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__thread__ = __dc_gen__spec__.fields[1].default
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
                    self.export == other.export and
                    self.thread == other.thread and
                    self.common == other.common and
                    self.section == other.section and
                    self.section_flags == other.section_flags
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('export', 'thread', 'common', 'section', 'section_flags'))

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
                self.export,
                self.thread,
                self.common,
                self.section,
                self.section_flags,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            export=__dc_gen__init__default__export__,
            thread=__dc_gen__init__default__thread__,
            common=__dc_gen__init__default__common__,
            section=__dc_gen__init__default__section__,
            section_flags=__dc_gen__init__default__section_flags__,
        ):
            __dc_gen__object_setattr__(self, 'export', export)
            __dc_gen__object_setattr__(self, 'thread', thread)
            __dc_gen__object_setattr__(self, 'common', common)
            __dc_gen__object_setattr__(self, 'section', section)
            __dc_gen__object_setattr__(self, 'section_flags', section_flags)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'export',
                'thread',
                'common',
                'section',
                'section_flags',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"export={self.export!r}, "
                f"thread={self.thread!r}, "
                f"common={self.common!r}, "
                f"section={self.section!r}, "
                f"section_flags={self.section_flags!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1596bc5c2b1cf43f309dde0611ea0c2735100b8b',
    spec_keys=(
        (
            "(((False, False, False, False, False, True, False, False, True, False, True, None, False, False, False, Fa"
            "lse, False, False), (), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (Fal"
            "se,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Operand'),
    ),
)
def _process_dataclass__1596bc5c2b1cf43f309dde0611ea0c2735100b8b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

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

    return _process_dataclass


@_register(
    installer_sha1='4fb88d5afe00b260e2e27b3b8e26977906d5673e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Param'),
    ),
)
def _process_dataclass__4fb88d5afe00b260e2e27b3b8e26977906d5673e():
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
                    self.name == other.name
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'name'))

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
                self.name,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            name,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'name', name)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'name',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"name={self.name!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2a5d90e4c0137d08a12249a122d1174a00e02c68',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('dst', True, True, None, True, False, None, True, None), 'instance', 'missing', False), (('incoming', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ("
            "'add',), (False, False), ((('dst', 'dst', (('__dc_gen__inline__dst__name__', 'name', 'None'), ('__dc_gen__"
            "inline__dst__cls__', 'cls', 'None')), ('dst', (('name', False, '__dc_gen__inline__dst__name__', None), ('c"
            "ls', False, '__dc_gen__inline__dst__cls__', None)), None), ('__dc_gen__inline__dst__name__', '__dc_gen__in"
            "line__dst__cls__'), (('__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__cls__'), None), None, False"
            ", None, True),), ('loc', '__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__cls__', 'incoming'), Fal"
            "se, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Phi'),
    ),
)
def _process_dataclass__2a5d90e4c0137d08a12249a122d1174a00e02c68():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
        __dc_gen__inline__cls__dst__ = __dc_gen__ctx__['paal.utils.dataclasses.inline.planning.InlinePlans']['dst'].cls_locals['dst']
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__TypeError__ = __dc_gen__globals__['__dc_gen__TypeError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__property__ = __dc_gen__globals__['__dc_gen__property__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__type__ = __dc_gen__globals__['__dc_gen__type__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.__dc_gen__inline__dst__name__ == other.__dc_gen__inline__dst__name__ and
                    self.__dc_gen__inline__dst__cls__ == other.__dc_gen__inline__dst__cls__ and
                    self.incoming == other.incoming
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'dst', 'incoming', '__dc_gen__inline__dst__name__', '__dc_gen__inline__dst__cls__'))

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
                (self.__dc_gen__inline__dst__name__, self.__dc_gen__inline__dst__cls__),
                self.incoming,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            incoming,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            if __dc_gen__type__(dst) is not __dc_gen__inline__cls__dst__:
                raise __dc_gen__TypeError__(f"expected {__dc_gen__inline__cls__dst__.__qualname__}, got {__dc_gen__type__(dst).__qualname__}")
            __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__name__', dst.name)
            __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__cls__', dst.cls)
            __dc_gen__object_setattr__(self, 'incoming', incoming)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'dst',
                'incoming',
            ),
            return_type=None,
        )

        def __dc_gen__property__dst__():
            @__dc_gen__property__
            def dst(self):
                return __dc_gen__inline__cls__dst__(
                    self.__dc_gen__inline__dst__name__,
                    self.__dc_gen__inline__dst__cls__,
                )

            return dst

        __dc_gen__set_cls_attr__(__class__, 'dst', __dc_gen__property__dst__(), 'replace', set_qualname=True)

        def __getstate__(self):
            return (
                self.loc,
                self.__dc_gen__inline__dst__name__,
                self.__dc_gen__inline__dst__cls__,
                self.incoming,
            )

        __dc_gen__set_cls_attr__(__class__, '__getstate__', __getstate__, 'skip', set_qualname=True)

        def __setstate__(
            self,
            state,
        ):
            __dc_gen__object_setattr__(self, 'loc', state[0])
            __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__name__', state[1])
            __dc_gen__object_setattr__(self, '__dc_gen__inline__dst__cls__', state[2])
            __dc_gen__object_setattr__(self, 'incoming', state[3])

        __dc_gen__set_cls_attr__(__class__, '__setstate__', __setstate__, 'skip', set_qualname=True)

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"incoming={self.incoming!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='348f8284388f932d0e1aa74511f93b28e3042f59',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False),"
            " (('value', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((Fal"
            "se,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'Ret'),
    ),
)
def _process_dataclass__348f8284388f932d0e1aa74511f93b28e3042f59():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__value__ = __dc_gen__spec__.fields[1].default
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

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'value'))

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
            value=__dc_gen__init__default__value__,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'value', value)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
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
        ('paal.qbe.frontend.il', 'Str'),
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
    installer_sha1='e4aed00540a8501af63d9027ff5fd80ab9bfa8fd',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('offset', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), "
            "((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'SymRef'),
    ),
)
def _process_dataclass__e4aed00540a8501af63d9027ff5fd80ab9bfa8fd():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__offset__ = __dc_gen__spec__.fields[1].default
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
                    self.offset == other.offset
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'offset'))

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
                self.offset,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            offset=__dc_gen__init__default__offset__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'offset', offset)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'offset',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"offset={self.offset!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6e23029e8e5b6e03b2776cc9b71d01b030040e9c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('loc', True, False, None, False, True, None, False, None), 'instance', 'value', False"
            "), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('variants"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('align', True, True, "
            "None, True, False, None, False, None), 'instance', 'value', False), (('union', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'value', False), (('dark_size', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False"
            ", False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'TypeDef'),
    ),
)
def _process_dataclass__6e23029e8e5b6e03b2776cc9b71d01b030040e9c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__align__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__dark_size__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__loc__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__union__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__variants__ = __dc_gen__spec__.fields[2].default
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
                    self.variants == other.variants and
                    self.align == other.align and
                    self.union == other.union and
                    self.dark_size == other.dark_size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loc', 'name', 'variants', 'align', 'union', 'dark_size'))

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
                self.variants,
                self.align,
                self.union,
                self.dark_size,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            variants=__dc_gen__init__default__variants__,
            align=__dc_gen__init__default__align__,
            union=__dc_gen__init__default__union__,
            dark_size=__dc_gen__init__default__dark_size__,
            *,
            loc=__dc_gen__init__default__loc__,
        ):
            __dc_gen__object_setattr__(self, 'loc', loc)
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'variants', variants)
            __dc_gen__object_setattr__(self, 'align', align)
            __dc_gen__object_setattr__(self, 'union', union)
            __dc_gen__object_setattr__(self, 'dark_size', dark_size)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loc',
                'name',
                'variants',
                'align',
                'union',
                'dark_size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"variants={self.variants!r}, "
                f"align={self.align!r}, "
                f"union={self.union!r}, "
                f"dark_size={self.dark_size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='235cbb4348a7ccf94eaaf5b2bfe057fa039dcb88',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('size', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('count', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ("
            "(False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.frontend.il', 'TypeField'),
    ),
)
def _process_dataclass__235cbb4348a7ccf94eaaf5b2bfe057fa039dcb88():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__count__ = __dc_gen__spec__.fields[1].default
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
                    self.size == other.size and
                    self.count == other.count
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('size', 'count'))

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
                self.size,
                self.count,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            size,
            count=__dc_gen__init__default__count__,
        ):
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'count', count)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'size',
                'count',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"size={self.size!r}, "
                f"count={self.count!r}"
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
        ('paal.qbe.frontend.il', 'VarArgs'),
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
    installer_sha1='35f30101cdda1992d88d1daa14b1e621066b9bd7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('fn', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.emitstate', 'EmitKey.Factory'),
    ),
)
def _process_dataclass__35f30101cdda1992d88d1daa14b1e621066b9bd7():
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
                    self.fn == other.fn
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('fn',))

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
                self.fn,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            fn,
        ):
            __dc_gen__object_setattr__(self, 'fn', fn)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'fn',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"fn={self.fn!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e8e450929d2ff8b1e49a338bc1324cf4fa64a632',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('ssa_input', True, True, None, True, False, None, False, None), 'instance', 'value', F"
            "alse), (('comments', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('te"
            "xtonly', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('trusted_ir', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'value', False), (('fast', True, True, None,"
            " True, False, None, False, None), 'instance', 'value', False), (('no_omit_fp', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'value', False), (('emit_eh_frame', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'value', False), (('verify_analyses', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'value', False), (('vectorize', True, True, None, True, False, None, False, None),"
            " 'instance', 'value', False), (('vectorize_fast_math', True, True, None, True, False, None, False, None), "
            "'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (),"
            " (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.options', 'CompileOptions'),
    ),
)
def _process_dataclass__e8e450929d2ff8b1e49a338bc1324cf4fa64a632():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__comments__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__emit_eh_frame__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__fast__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__no_omit_fp__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__ssa_input__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__textonly__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__trusted_ir__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__vectorize__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__vectorize_fast_math__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__verify_analyses__ = __dc_gen__spec__.fields[7].default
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
                    self.ssa_input == other.ssa_input and
                    self.comments == other.comments and
                    self.textonly == other.textonly and
                    self.trusted_ir == other.trusted_ir and
                    self.fast == other.fast and
                    self.no_omit_fp == other.no_omit_fp and
                    self.emit_eh_frame == other.emit_eh_frame and
                    self.verify_analyses == other.verify_analyses and
                    self.vectorize == other.vectorize and
                    self.vectorize_fast_math == other.vectorize_fast_math
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ssa_input', 'comments', 'textonly', 'trusted_ir', 'fast', 'no_omit_fp', 'emit_eh_frame', 'verify_analyses', 'vectorize', 'vectorize_fast_math'))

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
                self.ssa_input,
                self.comments,
                self.textonly,
                self.trusted_ir,
                self.fast,
                self.no_omit_fp,
                self.emit_eh_frame,
                self.verify_analyses,
                self.vectorize,
                self.vectorize_fast_math,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ssa_input=__dc_gen__init__default__ssa_input__,
            comments=__dc_gen__init__default__comments__,
            textonly=__dc_gen__init__default__textonly__,
            trusted_ir=__dc_gen__init__default__trusted_ir__,
            fast=__dc_gen__init__default__fast__,
            no_omit_fp=__dc_gen__init__default__no_omit_fp__,
            emit_eh_frame=__dc_gen__init__default__emit_eh_frame__,
            verify_analyses=__dc_gen__init__default__verify_analyses__,
            vectorize=__dc_gen__init__default__vectorize__,
            vectorize_fast_math=__dc_gen__init__default__vectorize_fast_math__,
        ):
            __dc_gen__object_setattr__(self, 'ssa_input', ssa_input)
            __dc_gen__object_setattr__(self, 'comments', comments)
            __dc_gen__object_setattr__(self, 'textonly', textonly)
            __dc_gen__object_setattr__(self, 'trusted_ir', trusted_ir)
            __dc_gen__object_setattr__(self, 'fast', fast)
            __dc_gen__object_setattr__(self, 'no_omit_fp', no_omit_fp)
            __dc_gen__object_setattr__(self, 'emit_eh_frame', emit_eh_frame)
            __dc_gen__object_setattr__(self, 'verify_analyses', verify_analyses)
            __dc_gen__object_setattr__(self, 'vectorize', vectorize)
            __dc_gen__object_setattr__(self, 'vectorize_fast_math', vectorize_fast_math)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ssa_input',
                'comments',
                'textonly',
                'trusted_ir',
                'fast',
                'no_omit_fp',
                'emit_eh_frame',
                'verify_analyses',
                'vectorize',
                'vectorize_fast_math',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ssa_input={self.ssa_input!r}, "
                f"comments={self.comments!r}, "
                f"textonly={self.textonly!r}, "
                f"trusted_ir={self.trusted_ir!r}, "
                f"fast={self.fast!r}, "
                f"no_omit_fp={self.no_omit_fp!r}, "
                f"emit_eh_frame={self.emit_eh_frame!r}, "
                f"verify_analyses={self.verify_analyses!r}, "
                f"vectorize={self.vectorize!r}, "
                f"vectorize_fast_math={self.vectorize_fast_math!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f7d8a3ea93b90ad4b5452435dc5fb7d128d9caeb',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('parse', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('cfg', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('ssa', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('mem', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False), (('gvn', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'value', False), (('ifopt', True, True, None, True, False, None, False, None), 'in"
            "stance', 'value', False), (('vect', True, True, None, True, False, None, False, None), 'instance', 'value'"
            ", False), (('abi', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('isel"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('live', True, True, N"
            "one, True, False, None, False, None), 'instance', 'value', False), (('spill', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False), (('rega', True, True, None, True, False, None, False, "
            "None), 'instance', 'value', False), (('other', True, True, None, True, False, None, False, None), 'instanc"
            "e', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,"
            "), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.options', 'DebugFlags'),
    ),
)
def _process_dataclass__f7d8a3ea93b90ad4b5452435dc5fb7d128d9caeb():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__abi__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__cfg__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__gvn__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__ifopt__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__isel__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__live__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__mem__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__other__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__parse__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__rega__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__spill__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__ssa__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__vect__ = __dc_gen__spec__.fields[6].default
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
                    self.parse == other.parse and
                    self.cfg == other.cfg and
                    self.ssa == other.ssa and
                    self.mem == other.mem and
                    self.gvn == other.gvn and
                    self.ifopt == other.ifopt and
                    self.vect == other.vect and
                    self.abi == other.abi and
                    self.isel == other.isel and
                    self.live == other.live and
                    self.spill == other.spill and
                    self.rega == other.rega and
                    self.other == other.other
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('parse', 'cfg', 'ssa', 'mem', 'gvn', 'ifopt', 'vect', 'abi', 'isel', 'live', 'spill', 'rega', 'other'))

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
                self.parse,
                self.cfg,
                self.ssa,
                self.mem,
                self.gvn,
                self.ifopt,
                self.vect,
                self.abi,
                self.isel,
                self.live,
                self.spill,
                self.rega,
                self.other,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            parse=__dc_gen__init__default__parse__,
            cfg=__dc_gen__init__default__cfg__,
            ssa=__dc_gen__init__default__ssa__,
            mem=__dc_gen__init__default__mem__,
            gvn=__dc_gen__init__default__gvn__,
            ifopt=__dc_gen__init__default__ifopt__,
            vect=__dc_gen__init__default__vect__,
            abi=__dc_gen__init__default__abi__,
            isel=__dc_gen__init__default__isel__,
            live=__dc_gen__init__default__live__,
            spill=__dc_gen__init__default__spill__,
            rega=__dc_gen__init__default__rega__,
            other=__dc_gen__init__default__other__,
        ):
            __dc_gen__object_setattr__(self, 'parse', parse)
            __dc_gen__object_setattr__(self, 'cfg', cfg)
            __dc_gen__object_setattr__(self, 'ssa', ssa)
            __dc_gen__object_setattr__(self, 'mem', mem)
            __dc_gen__object_setattr__(self, 'gvn', gvn)
            __dc_gen__object_setattr__(self, 'ifopt', ifopt)
            __dc_gen__object_setattr__(self, 'vect', vect)
            __dc_gen__object_setattr__(self, 'abi', abi)
            __dc_gen__object_setattr__(self, 'isel', isel)
            __dc_gen__object_setattr__(self, 'live', live)
            __dc_gen__object_setattr__(self, 'spill', spill)
            __dc_gen__object_setattr__(self, 'rega', rega)
            __dc_gen__object_setattr__(self, 'other', other)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'parse',
                'cfg',
                'ssa',
                'mem',
                'gvn',
                'ifopt',
                'vect',
                'abi',
                'isel',
                'live',
                'spill',
                'rega',
                'other',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"parse={self.parse!r}, "
                f"cfg={self.cfg!r}, "
                f"ssa={self.ssa!r}, "
                f"mem={self.mem!r}, "
                f"gvn={self.gvn!r}, "
                f"ifopt={self.ifopt!r}, "
                f"vect={self.vect!r}, "
                f"abi={self.abi!r}, "
                f"isel={self.isel!r}, "
                f"live={self.live!r}, "
                f"spill={self.spill!r}, "
                f"rega={self.rega!r}, "
                f"other={self.other!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4f5bd0738911af0764b8704b0e62a189dbe0172f',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('path', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('line', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((Fa"
            "lse,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.options', 'SourceLoc'),
    ),
)
def _process_dataclass__4f5bd0738911af0764b8704b0e62a189dbe0172f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__line__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__path__ = __dc_gen__spec__.fields[0].default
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
                    self.path == other.path and
                    self.line == other.line
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            path=__dc_gen__init__default__path__,
            line=__dc_gen__init__default__line__,
        ):
            self.path = path
            self.line = line

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'path',
                'line',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"path={self.path!r}, "
                f"line={self.line!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='979c9d1b1fb010ed0bf4639bca57d19940b43255',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'factory', Fa"
            "lse), (('base', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('index'"
            ", True, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('scale', True, True, "
            "None, True, False, 'i32', False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',)"
            ", (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Addr'),
    ),
)
def _process_dataclass__979c9d1b1fb010ed0bf4639bca57d19940b43255():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__base__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__index__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__scale__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__factory__offset__ = __dc_gen__spec__.fields[0].default_factory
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
                    self.offset == other.offset and
                    self.base == other.base and
                    self.index == other.index and
                    self.scale == other.scale
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            offset=__dc_gen__HAS_DEFAULT_FACTORY__,
            base=__dc_gen__init__default__base__,
            index=__dc_gen__init__default__index__,
            scale=__dc_gen__init__default__scale__,
        ):
            self.offset = __dc_gen__init__factory__offset__() if offset is __dc_gen__HAS_DEFAULT_FACTORY__ else offset
            self.base = base
            self.index = index
            self.scale = scale

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'offset',
                'base',
                'index',
                'scale',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"offset={self.offset!r}, "
                f"base={self.base!r}, "
                f"index={self.index!r}, "
                f"scale={self.scale!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cb59341ea9d7a4b7b5d3fe6a9b74537cd62e10ff',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('type', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False"
            "), (('base', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('offset', "
            "True, True, None, True, False, 'i64', False, None), 'instance', 'value', False), (('sym', True, True, None"
            ", True, False, None, True, None), 'instance', 'value', False), (('loc_sz', True, True, None, True, False, "
            "'i32', False, None), 'instance', 'value', False), (('loc_m', True, True, None, True, False, None, False, N"
            "one), 'instance', 'value', False), (('slot', True, True, None, True, False, None, False, None), 'instance'"
            ", 'value', 'short')), False), ((False,), (), ('set_none',), (False, False), ((('sym', 'sym', (('__dc_gen__"
            "inline__sym__type__', 'type', '0'), ('__dc_gen__inline__sym__id__', 'id', '0')), ('sym', (('type', False, "
            "'__dc_gen__inline__sym__type__', None), ('id', False, '__dc_gen__inline__sym__id__', None)), None), ('__dc"
            "_gen__inline__sym__type__', '__dc_gen__inline__sym__id__'), (('__dc_gen__inline__sym__type__', '__dc_gen__"
            "inline__sym__id__'), None), None, False, None, True),), (), False, False), (), (False,), (False,), (None,)"
            ", (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Alias'),
    ),
)
def _process_dataclass__cb59341ea9d7a4b7b5d3fe6a9b74537cd62e10ff():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__base__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__loc_m__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__loc_sz__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__offset__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__slot__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__sym__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[0].default
        __dc_gen__inline__cls__sym__ = __dc_gen__ctx__['paal.utils.dataclasses.inline.planning.InlinePlans']['sym'].cls_locals['sym']
        __dc_gen__TypeError__ = __dc_gen__globals__['__dc_gen__TypeError__']
        __dc_gen__property__ = __dc_gen__globals__['__dc_gen__property__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']
        __dc_gen__type__ = __dc_gen__globals__['__dc_gen__type__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.type == other.type and
                    self.base == other.base and
                    self.offset == other.offset and
                    self.__dc_gen__inline__sym__type__ == other.__dc_gen__inline__sym__type__ and
                    self.__dc_gen__inline__sym__id__ == other.__dc_gen__inline__sym__id__ and
                    self.loc_sz == other.loc_sz and
                    self.loc_m == other.loc_m and
                    self.slot == other.slot
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            type=__dc_gen__init__default__type__,
            base=__dc_gen__init__default__base__,
            offset=__dc_gen__init__default__offset__,
            sym=__dc_gen__init__default__sym__,
            loc_sz=__dc_gen__init__default__loc_sz__,
            loc_m=__dc_gen__init__default__loc_m__,
            slot=__dc_gen__init__default__slot__,
        ):
            self.type = type
            self.base = base
            self.offset = offset
            if __dc_gen__type__(sym) is not __dc_gen__inline__cls__sym__:
                raise __dc_gen__TypeError__(f"expected {__dc_gen__inline__cls__sym__.__qualname__}, got {__dc_gen__type__(sym).__qualname__}")
            self.__dc_gen__inline__sym__type__ = sym.type
            self.__dc_gen__inline__sym__id__ = sym.id
            self.loc_sz = loc_sz
            self.loc_m = loc_m
            self.slot = slot

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type',
                'base',
                'offset',
                'sym',
                'loc_sz',
                'loc_m',
                'slot',
            ),
            return_type=None,
        )

        def __dc_gen__property__sym__():
            @__dc_gen__property__
            def sym(self):
                return __dc_gen__inline__cls__sym__(
                    self.__dc_gen__inline__sym__type__,
                    self.__dc_gen__inline__sym__id__,
                )

            @sym.setter
            def sym(
                self,
                value,
            ):
                if __dc_gen__type__(value) is not __dc_gen__inline__cls__sym__:
                    raise __dc_gen__TypeError__(f"expected {__dc_gen__inline__cls__sym__.__qualname__}, got {__dc_gen__type__(value).__qualname__}")
                self.__dc_gen__inline__sym__type__ = value.type
                self.__dc_gen__inline__sym__id__ = value.id

            return sym

        __dc_gen__set_cls_attr__(__class__, 'sym', __dc_gen__property__sym__(), 'replace', set_qualname=True)

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"type={self.type!r}")
            parts.append(f"base={self.base!r}")
            parts.append(f"offset={self.offset!r}")
            parts.append(f"sym={self.sym!r}")
            parts.append(f"loc_sz={self.loc_sz!r}")
            parts.append(f"loc_m={self.loc_m!r}")
            if (s := __dc_gen__short_repr__(self.slot)) is not None:
                parts.append(f"slot={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f0d02f22123db020fa4e4bd86a78f62076dcbda7',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, False, True, False, True, True, False, False, False, Fals"
            "e, False, False), ((('cap', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False"
            "), (('r', True, True, None, True, False, False, False, None), 'instance', 'value', False), (('s', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'factory', 'short')), False), ((False,), (), ('none"
            "',), (False, True), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'BSet'),
    ),
)
def _process_dataclass__f0d02f22123db020fa4e4bd86a78f62076dcbda7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cap__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__r__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__s__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            cap=__dc_gen__init__default__cap__,
            r=__dc_gen__init__default__r__,
            s=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.cap = cap
            self.r = r
            self.s = __dc_gen__init__factory__s__() if s is __dc_gen__HAS_DEFAULT_FACTORY__ else s
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cap',
                'r',
                's',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"cap={self.cap!r}")
            parts.append(f"r={self.r!r}")
            if (s := __dc_gen__short_repr__(self.s)) is not None:
                parts.append(f"s={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='26588eebe965a54505fe8a7fa4d9927aea76e317',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('phi', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'"
            "), (('ins', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('jmp', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'factory', False), (('s1', True, True, None,"
            " True, False, None, False, None), 'instance', 'value', 'short'), (('s2', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', 'short'), (('targets', True, True, None, True, False, None, False, "
            "None), 'instance', 'value', 'short'), (('link', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'value', 'short'), (('id', True, True, None, True, False, 'i32', False, None), 'instance', 'value', F"
            "alse), (('visit', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('idom"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('dom', True, True, "
            "None, True, False, None, False, None), 'instance', 'value', 'short'), (('dlink', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'value', 'short'), (('fron', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'value', 'short'), (('depth', True, True, None, True, False, 'i32', False, None), "
            "'instance', 'value', False), (('pred', True, True, None, True, False, None, False, None), 'instance', 'fac"
            "tory', 'short'), (('in_', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short"
            "'), (('out', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('gen', "
            "True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('nlive0', True, True"
            ", None, True, False, 'i32', False, None), 'instance', 'value', False), (('nlive1', True, True, None, True,"
            " False, 'i32', False, None), 'instance', 'value', False), (('loop', True, True, None, True, False, 'i32', "
            "False, None), 'instance', 'value', False), (('name', True, True, None, True, False, None, False, None), 'i"
            "nstance', 'value', False), (('comments', True, True, None, True, False, None, False, None), 'instance', 'v"
            "alue', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False"
            ",), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Blk'),
    ),
)
def _process_dataclass__26588eebe965a54505fe8a7fa4d9927aea76e317():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__comments__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__depth__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__dlink__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__dom__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__fron__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__id__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__idom__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__link__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__loop__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__name__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__nlive0__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__nlive1__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__phi__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__s1__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__s2__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__targets__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__visit__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__factory__gen__ = __dc_gen__spec__.fields[17].default_factory
        __dc_gen__init__factory__in___ = __dc_gen__spec__.fields[15].default_factory
        __dc_gen__init__factory__ins__ = __dc_gen__spec__.fields[1].default_factory
        __dc_gen__init__factory__jmp__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__init__factory__out__ = __dc_gen__spec__.fields[16].default_factory
        __dc_gen__init__factory__pred__ = __dc_gen__spec__.fields[14].default_factory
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
                    self.phi == other.phi and
                    self.ins == other.ins and
                    self.jmp == other.jmp and
                    self.s1 == other.s1 and
                    self.s2 == other.s2 and
                    self.targets == other.targets and
                    self.link == other.link and
                    self.id == other.id and
                    self.visit == other.visit and
                    self.idom == other.idom and
                    self.dom == other.dom and
                    self.dlink == other.dlink and
                    self.fron == other.fron and
                    self.depth == other.depth and
                    self.pred == other.pred and
                    self.in_ == other.in_ and
                    self.out == other.out and
                    self.gen == other.gen and
                    self.nlive0 == other.nlive0 and
                    self.nlive1 == other.nlive1 and
                    self.loop == other.loop and
                    self.name == other.name and
                    self.comments == other.comments
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            phi=__dc_gen__init__default__phi__,
            ins=__dc_gen__HAS_DEFAULT_FACTORY__,
            jmp=__dc_gen__HAS_DEFAULT_FACTORY__,
            s1=__dc_gen__init__default__s1__,
            s2=__dc_gen__init__default__s2__,
            targets=__dc_gen__init__default__targets__,
            link=__dc_gen__init__default__link__,
            id=__dc_gen__init__default__id__,
            visit=__dc_gen__init__default__visit__,
            idom=__dc_gen__init__default__idom__,
            dom=__dc_gen__init__default__dom__,
            dlink=__dc_gen__init__default__dlink__,
            fron=__dc_gen__init__default__fron__,
            depth=__dc_gen__init__default__depth__,
            pred=__dc_gen__HAS_DEFAULT_FACTORY__,
            in_=__dc_gen__HAS_DEFAULT_FACTORY__,
            out=__dc_gen__HAS_DEFAULT_FACTORY__,
            gen=__dc_gen__HAS_DEFAULT_FACTORY__,
            nlive0=__dc_gen__init__default__nlive0__,
            nlive1=__dc_gen__init__default__nlive1__,
            loop=__dc_gen__init__default__loop__,
            name=__dc_gen__init__default__name__,
            comments=__dc_gen__init__default__comments__,
        ):
            self.phi = phi
            self.ins = __dc_gen__init__factory__ins__() if ins is __dc_gen__HAS_DEFAULT_FACTORY__ else ins
            self.jmp = __dc_gen__init__factory__jmp__() if jmp is __dc_gen__HAS_DEFAULT_FACTORY__ else jmp
            self.s1 = s1
            self.s2 = s2
            self.targets = targets
            self.link = link
            self.id = id
            self.visit = visit
            self.idom = idom
            self.dom = dom
            self.dlink = dlink
            self.fron = fron
            self.depth = depth
            self.pred = __dc_gen__init__factory__pred__() if pred is __dc_gen__HAS_DEFAULT_FACTORY__ else pred
            self.in_ = __dc_gen__init__factory__in___() if in_ is __dc_gen__HAS_DEFAULT_FACTORY__ else in_
            self.out = __dc_gen__init__factory__out__() if out is __dc_gen__HAS_DEFAULT_FACTORY__ else out
            self.gen = __dc_gen__init__factory__gen__() if gen is __dc_gen__HAS_DEFAULT_FACTORY__ else gen
            self.nlive0 = nlive0
            self.nlive1 = nlive1
            self.loop = loop
            self.name = name
            self.comments = comments

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'phi',
                'ins',
                'jmp',
                's1',
                's2',
                'targets',
                'link',
                'id',
                'visit',
                'idom',
                'dom',
                'dlink',
                'fron',
                'depth',
                'pred',
                'in_',
                'out',
                'gen',
                'nlive0',
                'nlive1',
                'loop',
                'name',
                'comments',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.phi)) is not None:
                parts.append(f"phi={s}")
            if (s := __dc_gen__short_repr__(self.ins)) is not None:
                parts.append(f"ins={s}")
            parts.append(f"jmp={self.jmp!r}")
            if (s := __dc_gen__short_repr__(self.s1)) is not None:
                parts.append(f"s1={s}")
            if (s := __dc_gen__short_repr__(self.s2)) is not None:
                parts.append(f"s2={s}")
            if (s := __dc_gen__short_repr__(self.targets)) is not None:
                parts.append(f"targets={s}")
            if (s := __dc_gen__short_repr__(self.link)) is not None:
                parts.append(f"link={s}")
            parts.append(f"id={self.id!r}")
            parts.append(f"visit={self.visit!r}")
            if (s := __dc_gen__short_repr__(self.idom)) is not None:
                parts.append(f"idom={s}")
            if (s := __dc_gen__short_repr__(self.dom)) is not None:
                parts.append(f"dom={s}")
            if (s := __dc_gen__short_repr__(self.dlink)) is not None:
                parts.append(f"dlink={s}")
            if (s := __dc_gen__short_repr__(self.fron)) is not None:
                parts.append(f"fron={s}")
            parts.append(f"depth={self.depth!r}")
            if (s := __dc_gen__short_repr__(self.pred)) is not None:
                parts.append(f"pred={s}")
            if (s := __dc_gen__short_repr__(self.in_)) is not None:
                parts.append(f"in_={s}")
            if (s := __dc_gen__short_repr__(self.out)) is not None:
                parts.append(f"out={s}")
            if (s := __dc_gen__short_repr__(self.gen)) is not None:
                parts.append(f"gen={s}")
            parts.append(f"nlive0={self.nlive0!r}")
            parts.append(f"nlive1={self.nlive1!r}")
            parts.append(f"loop={self.loop!r}")
            parts.append(f"name={self.name!r}")
            if (s := __dc_gen__short_repr__(self.comments)) is not None:
                parts.append(f"comments={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='901e7a1d373ed126aa1ed67ef80533c8b08718f2',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, None, False, False, False, False"
            ", False, False), ((('site_id', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('handler', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('c"
            "tx', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('handler_indirect"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('ctx_indirect', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('is_ret', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'value', False), (('sparse_regs', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False), (('vals', True, True, None, True, False, None, False, "
            "None), 'instance', 'factory', 'short'), (('val_cls', True, True, None, True, False, None, False, None), 'i"
            "nstance', 'factory', 'short'), (('val_is_addr', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'factory', 'short'), (('locs', True, True, None, True, False, None, False, None), 'instance', 'factor"
            "y', 'short'), (('live_regs', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            ")), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), "
            "(None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'ColdSite'),
    ),
)
def _process_dataclass__901e7a1d373ed126aa1ed67ef80533c8b08718f2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__ctx_indirect__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__handler_indirect__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__is_ret__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__live_regs__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__sparse_regs__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__factory__locs__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory__val_cls__ = __dc_gen__spec__.fields[8].default_factory
        __dc_gen__init__factory__val_is_addr__ = __dc_gen__spec__.fields[9].default_factory
        __dc_gen__init__factory__vals__ = __dc_gen__spec__.fields[7].default_factory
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
                    self.site_id == other.site_id and
                    self.handler == other.handler and
                    self.ctx == other.ctx and
                    self.handler_indirect == other.handler_indirect and
                    self.ctx_indirect == other.ctx_indirect and
                    self.is_ret == other.is_ret and
                    self.sparse_regs == other.sparse_regs and
                    self.vals == other.vals and
                    self.val_cls == other.val_cls and
                    self.val_is_addr == other.val_is_addr and
                    self.locs == other.locs and
                    self.live_regs == other.live_regs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            site_id,
            handler,
            ctx,
            handler_indirect=__dc_gen__init__default__handler_indirect__,
            ctx_indirect=__dc_gen__init__default__ctx_indirect__,
            is_ret=__dc_gen__init__default__is_ret__,
            sparse_regs=__dc_gen__init__default__sparse_regs__,
            vals=__dc_gen__HAS_DEFAULT_FACTORY__,
            val_cls=__dc_gen__HAS_DEFAULT_FACTORY__,
            val_is_addr=__dc_gen__HAS_DEFAULT_FACTORY__,
            locs=__dc_gen__HAS_DEFAULT_FACTORY__,
            live_regs=__dc_gen__init__default__live_regs__,
        ):
            self.site_id = site_id
            self.handler = handler
            self.ctx = ctx
            self.handler_indirect = handler_indirect
            self.ctx_indirect = ctx_indirect
            self.is_ret = is_ret
            self.sparse_regs = sparse_regs
            self.vals = __dc_gen__init__factory__vals__() if vals is __dc_gen__HAS_DEFAULT_FACTORY__ else vals
            self.val_cls = __dc_gen__init__factory__val_cls__() if val_cls is __dc_gen__HAS_DEFAULT_FACTORY__ else val_cls
            self.val_is_addr = __dc_gen__init__factory__val_is_addr__() if val_is_addr is __dc_gen__HAS_DEFAULT_FACTORY__ else val_is_addr
            self.locs = __dc_gen__init__factory__locs__() if locs is __dc_gen__HAS_DEFAULT_FACTORY__ else locs
            self.live_regs = live_regs

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'site_id',
                'handler',
                'ctx',
                'handler_indirect',
                'ctx_indirect',
                'is_ret',
                'sparse_regs',
                'vals',
                'val_cls',
                'val_is_addr',
                'locs',
                'live_regs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"site_id={self.site_id!r}")
            parts.append(f"handler={self.handler!r}")
            parts.append(f"ctx={self.ctx!r}")
            parts.append(f"handler_indirect={self.handler_indirect!r}")
            parts.append(f"ctx_indirect={self.ctx_indirect!r}")
            parts.append(f"is_ret={self.is_ret!r}")
            parts.append(f"sparse_regs={self.sparse_regs!r}")
            if (s := __dc_gen__short_repr__(self.vals)) is not None:
                parts.append(f"vals={s}")
            if (s := __dc_gen__short_repr__(self.val_cls)) is not None:
                parts.append(f"val_cls={s}")
            if (s := __dc_gen__short_repr__(self.val_is_addr)) is not None:
                parts.append(f"val_is_addr={s}")
            if (s := __dc_gen__short_repr__(self.locs)) is not None:
                parts.append(f"locs={s}")
            parts.append(f"live_regs={self.live_regs!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bd1bb091510248ab208ce9f7352f379b577cebe8',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('type', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False"
            "), (('sym', True, True, None, True, False, None, True, None), 'instance', 'value', False), (('bits', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('flt', True, True, None, True"
            ", False, 'i32', False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, "
            "False), ((('sym', 'sym', (('__dc_gen__inline__sym__type__', 'type', '0'), ('__dc_gen__inline__sym__id__', "
            "'id', '0')), ('sym', (('type', False, '__dc_gen__inline__sym__type__', None), ('id', False, '__dc_gen__inl"
            "ine__sym__id__', None)), None), ('__dc_gen__inline__sym__type__', '__dc_gen__inline__sym__id__'), (('__dc_"
            "gen__inline__sym__type__', '__dc_gen__inline__sym__id__'), None), None, False, None, True),), (), False, F"
            "alse), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Con'),
    ),
)
def _process_dataclass__bd1bb091510248ab208ce9f7352f379b577cebe8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__bits__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__flt__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__sym__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[0].default
        __dc_gen__inline__cls__sym__ = __dc_gen__ctx__['paal.utils.dataclasses.inline.planning.InlinePlans']['sym'].cls_locals['sym']
        __dc_gen__TypeError__ = __dc_gen__globals__['__dc_gen__TypeError__']
        __dc_gen__property__ = __dc_gen__globals__['__dc_gen__property__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__type__ = __dc_gen__globals__['__dc_gen__type__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.type == other.type and
                    self.__dc_gen__inline__sym__type__ == other.__dc_gen__inline__sym__type__ and
                    self.__dc_gen__inline__sym__id__ == other.__dc_gen__inline__sym__id__ and
                    self.bits == other.bits and
                    self.flt == other.flt
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            type=__dc_gen__init__default__type__,
            sym=__dc_gen__init__default__sym__,
            bits=__dc_gen__init__default__bits__,
            flt=__dc_gen__init__default__flt__,
        ):
            self.type = type
            if __dc_gen__type__(sym) is not __dc_gen__inline__cls__sym__:
                raise __dc_gen__TypeError__(f"expected {__dc_gen__inline__cls__sym__.__qualname__}, got {__dc_gen__type__(sym).__qualname__}")
            self.__dc_gen__inline__sym__type__ = sym.type
            self.__dc_gen__inline__sym__id__ = sym.id
            self.bits = bits
            self.flt = flt

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type',
                'sym',
                'bits',
                'flt',
            ),
            return_type=None,
        )

        def __dc_gen__property__sym__():
            @__dc_gen__property__
            def sym(self):
                return __dc_gen__inline__cls__sym__(
                    self.__dc_gen__inline__sym__type__,
                    self.__dc_gen__inline__sym__id__,
                )

            @sym.setter
            def sym(
                self,
                value,
            ):
                if __dc_gen__type__(value) is not __dc_gen__inline__cls__sym__:
                    raise __dc_gen__TypeError__(f"expected {__dc_gen__inline__cls__sym__.__qualname__}, got {__dc_gen__type__(value).__qualname__}")
                self.__dc_gen__inline__sym__type__ = value.type
                self.__dc_gen__inline__sym__id__ = value.id

            return sym

        __dc_gen__set_cls_attr__(__class__, 'sym', __dc_gen__property__sym__(), 'replace', set_qualname=True)

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type={self.type!r}, "
                f"sym={self.sym!r}, "
                f"bits={self.bits!r}, "
                f"flt={self.flt!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='14b950fe3d0c60ac13a38014f5e2bf9c8d052890',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, 'auto', False, False, False, Fal"
            "se, False, False), ((('type', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e), (('name', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('lnk', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'value', False), (('num', True, True, None, Tr"
            "ue, False, False, False, None), 'instance', 'value', False), (('str_', True, True, None, True, False, None"
            ", False, None), 'instance', 'value', False), (('ref_name', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', False), (('ref_off', True, True, None, True, False, None, False, None), 'instance"
            "', 'value', False), (('isref', True, True, None, True, False, None, False, None), 'instance', 'value', Fal"
            "se), (('isstr', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ("
            "(False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (Non"
            "e,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Dat'),
    ),
)
def _process_dataclass__14b950fe3d0c60ac13a38014f5e2bf9c8d052890():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__isref__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__isstr__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__lnk__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__name__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__num__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__ref_name__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__ref_off__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__str___ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[0].default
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
                    self.type == other.type and
                    self.name == other.name and
                    self.lnk == other.lnk and
                    self.num == other.num and
                    self.str_ == other.str_ and
                    self.ref_name == other.ref_name and
                    self.ref_off == other.ref_off and
                    self.isref == other.isref and
                    self.isstr == other.isstr
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            type=__dc_gen__init__default__type__,
            name=__dc_gen__init__default__name__,
            lnk=__dc_gen__init__default__lnk__,
            num=__dc_gen__init__default__num__,
            str_=__dc_gen__init__default__str___,
            ref_name=__dc_gen__init__default__ref_name__,
            ref_off=__dc_gen__init__default__ref_off__,
            isref=__dc_gen__init__default__isref__,
            isstr=__dc_gen__init__default__isstr__,
        ):
            self.type = type
            self.name = name
            self.lnk = lnk
            self.num = num
            self.str_ = str_
            self.ref_name = ref_name
            self.ref_off = ref_off
            self.isref = isref
            self.isstr = isstr

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type',
                'name',
                'lnk',
                'num',
                'str_',
                'ref_name',
                'ref_off',
                'isref',
                'isstr',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type={self.type!r}, "
                f"name={self.name!r}, "
                f"lnk={self.lnk!r}, "
                f"num={self.num!r}, "
                f"str_={self.str_!r}, "
                f"ref_name={self.ref_name!r}, "
                f"ref_off={self.ref_off!r}, "
                f"isref={self.isref!r}, "
                f"isstr={self.isstr!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='86456d060618c09fd7da186ae71837cf264568c5',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('type', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False"
            "), (('len', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False)), False), ((Fa"
            "lse,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Field'),
    ),
)
def _process_dataclass__86456d060618c09fd7da186ae71837cf264568c5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__len__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[0].default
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
                    self.type == other.type and
                    self.len == other.len
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            type=__dc_gen__init__default__type__,
            len=__dc_gen__init__default__len__,
        ):
            self.type = type
            self.len = len

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type',
                'len',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type={self.type!r}, "
                f"len={self.len!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c0a9b9e33204b95d4420321c894037a8697cb310',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('start', True, True, None, True, False, None, False, None), 'instance', 'value', 'sho"
            "rt'), (('tmp', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('con'"
            ", True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('con_index', True,"
            " True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('con_bits', True, True, N"
            "one, True, False, None, False, None), 'instance', 'factory', 'short'), (('con_indexed', True, True, None, "
            "True, False, None, False, None), 'instance', 'value', False), (('mem', True, True, None, True, False, None"
            ", False, None), 'instance', 'factory', 'short'), (('nblk', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', False), (('retty', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False), (('retr', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ", (('rpo', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('reg', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', False), (('slot', True, True, None, "
            "True, False, None, False, None), 'instance', 'value', False), (('first_spill_slot', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False), (('salign', True, True, None, True, False, None,"
            " False, None), 'instance', 'value', False), (('vararg', True, True, None, True, False, None, False, None),"
            " 'instance', 'value', False), (('dynalloc', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False), (('leaf', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ", (('name', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('lnk', True,"
            " True, None, True, False, None, False, None), 'instance', 'factory', False), (('cold_sites', True, True, N"
            "one, True, False, None, False, None), 'instance', 'factory', 'short'), (('tmp_counter', True, True, None, "
            "True, False, None, False, None), 'instance', 'value', False), (('blks', True, False, None, False, False, N"
            "one, False, None), 'instance', 'factory', False), (('phis', True, False, None, False, False, None, False, "
            "None), 'instance', 'factory', False), (('use_tag', True, False, None, False, False, None, False, None), 'i"
            "nstance', 'factory', False), (('use_obj', True, False, None, False, False, None, False, None), 'instance',"
            " 'factory', False), (('use_len', True, False, None, False, False, None, False, None), 'instance', 'value',"
            " False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (Fal"
            "se,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Fn'),
    ),
)
def _process_dataclass__c0a9b9e33204b95d4420321c894037a8697cb310():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__con_indexed__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__dynalloc__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__first_spill_slot__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__leaf__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__name__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__nblk__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__reg__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__retr__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__retty__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__salign__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__slot__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__start__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__tmp_counter__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__use_len__ = __dc_gen__spec__.fields[26].default
        __dc_gen__init__default__vararg__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__factory__blks__ = __dc_gen__spec__.fields[22].default_factory
        __dc_gen__init__factory__cold_sites__ = __dc_gen__spec__.fields[20].default_factory
        __dc_gen__init__factory__con__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__init__factory__con_bits__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__init__factory__con_index__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__lnk__ = __dc_gen__spec__.fields[19].default_factory
        __dc_gen__init__factory__mem__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__phis__ = __dc_gen__spec__.fields[23].default_factory
        __dc_gen__init__factory__rpo__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory__tmp__ = __dc_gen__spec__.fields[1].default_factory
        __dc_gen__init__factory__use_obj__ = __dc_gen__spec__.fields[25].default_factory
        __dc_gen__init__factory__use_tag__ = __dc_gen__spec__.fields[24].default_factory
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
                    self.start == other.start and
                    self.tmp == other.tmp and
                    self.con == other.con and
                    self.con_index == other.con_index and
                    self.con_bits == other.con_bits and
                    self.con_indexed == other.con_indexed and
                    self.mem == other.mem and
                    self.nblk == other.nblk and
                    self.retty == other.retty and
                    self.retr == other.retr and
                    self.rpo == other.rpo and
                    self.reg == other.reg and
                    self.slot == other.slot and
                    self.first_spill_slot == other.first_spill_slot and
                    self.salign == other.salign and
                    self.vararg == other.vararg and
                    self.dynalloc == other.dynalloc and
                    self.leaf == other.leaf and
                    self.name == other.name and
                    self.lnk == other.lnk and
                    self.cold_sites == other.cold_sites and
                    self.tmp_counter == other.tmp_counter
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            start=__dc_gen__init__default__start__,
            tmp=__dc_gen__HAS_DEFAULT_FACTORY__,
            con=__dc_gen__HAS_DEFAULT_FACTORY__,
            con_index=__dc_gen__HAS_DEFAULT_FACTORY__,
            con_bits=__dc_gen__HAS_DEFAULT_FACTORY__,
            con_indexed=__dc_gen__init__default__con_indexed__,
            mem=__dc_gen__HAS_DEFAULT_FACTORY__,
            nblk=__dc_gen__init__default__nblk__,
            retty=__dc_gen__init__default__retty__,
            retr=__dc_gen__init__default__retr__,
            rpo=__dc_gen__HAS_DEFAULT_FACTORY__,
            reg=__dc_gen__init__default__reg__,
            slot=__dc_gen__init__default__slot__,
            first_spill_slot=__dc_gen__init__default__first_spill_slot__,
            salign=__dc_gen__init__default__salign__,
            vararg=__dc_gen__init__default__vararg__,
            dynalloc=__dc_gen__init__default__dynalloc__,
            leaf=__dc_gen__init__default__leaf__,
            name=__dc_gen__init__default__name__,
            lnk=__dc_gen__HAS_DEFAULT_FACTORY__,
            cold_sites=__dc_gen__HAS_DEFAULT_FACTORY__,
            tmp_counter=__dc_gen__init__default__tmp_counter__,
            blks=__dc_gen__HAS_DEFAULT_FACTORY__,
            phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            use_tag=__dc_gen__HAS_DEFAULT_FACTORY__,
            use_obj=__dc_gen__HAS_DEFAULT_FACTORY__,
            use_len=__dc_gen__init__default__use_len__,
        ):
            self.start = start
            self.tmp = __dc_gen__init__factory__tmp__() if tmp is __dc_gen__HAS_DEFAULT_FACTORY__ else tmp
            self.con = __dc_gen__init__factory__con__() if con is __dc_gen__HAS_DEFAULT_FACTORY__ else con
            self.con_index = __dc_gen__init__factory__con_index__() if con_index is __dc_gen__HAS_DEFAULT_FACTORY__ else con_index
            self.con_bits = __dc_gen__init__factory__con_bits__() if con_bits is __dc_gen__HAS_DEFAULT_FACTORY__ else con_bits
            self.con_indexed = con_indexed
            self.mem = __dc_gen__init__factory__mem__() if mem is __dc_gen__HAS_DEFAULT_FACTORY__ else mem
            self.nblk = nblk
            self.retty = retty
            self.retr = retr
            self.rpo = __dc_gen__init__factory__rpo__() if rpo is __dc_gen__HAS_DEFAULT_FACTORY__ else rpo
            self.reg = reg
            self.slot = slot
            self.first_spill_slot = first_spill_slot
            self.salign = salign
            self.vararg = vararg
            self.dynalloc = dynalloc
            self.leaf = leaf
            self.name = name
            self.lnk = __dc_gen__init__factory__lnk__() if lnk is __dc_gen__HAS_DEFAULT_FACTORY__ else lnk
            self.cold_sites = __dc_gen__init__factory__cold_sites__() if cold_sites is __dc_gen__HAS_DEFAULT_FACTORY__ else cold_sites
            self.tmp_counter = tmp_counter
            self.blks = __dc_gen__init__factory__blks__() if blks is __dc_gen__HAS_DEFAULT_FACTORY__ else blks
            self.phis = __dc_gen__init__factory__phis__() if phis is __dc_gen__HAS_DEFAULT_FACTORY__ else phis
            self.use_tag = __dc_gen__init__factory__use_tag__() if use_tag is __dc_gen__HAS_DEFAULT_FACTORY__ else use_tag
            self.use_obj = __dc_gen__init__factory__use_obj__() if use_obj is __dc_gen__HAS_DEFAULT_FACTORY__ else use_obj
            self.use_len = use_len

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'start',
                'tmp',
                'con',
                'con_index',
                'con_bits',
                'con_indexed',
                'mem',
                'nblk',
                'retty',
                'retr',
                'rpo',
                'reg',
                'slot',
                'first_spill_slot',
                'salign',
                'vararg',
                'dynalloc',
                'leaf',
                'name',
                'lnk',
                'cold_sites',
                'tmp_counter',
                'blks',
                'phis',
                'use_tag',
                'use_obj',
                'use_len',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.start)) is not None:
                parts.append(f"start={s}")
            if (s := __dc_gen__short_repr__(self.tmp)) is not None:
                parts.append(f"tmp={s}")
            if (s := __dc_gen__short_repr__(self.con)) is not None:
                parts.append(f"con={s}")
            if (s := __dc_gen__short_repr__(self.con_index)) is not None:
                parts.append(f"con_index={s}")
            if (s := __dc_gen__short_repr__(self.con_bits)) is not None:
                parts.append(f"con_bits={s}")
            parts.append(f"con_indexed={self.con_indexed!r}")
            if (s := __dc_gen__short_repr__(self.mem)) is not None:
                parts.append(f"mem={s}")
            parts.append(f"nblk={self.nblk!r}")
            parts.append(f"retty={self.retty!r}")
            parts.append(f"retr={self.retr!r}")
            if (s := __dc_gen__short_repr__(self.rpo)) is not None:
                parts.append(f"rpo={s}")
            parts.append(f"reg={self.reg!r}")
            parts.append(f"slot={self.slot!r}")
            parts.append(f"first_spill_slot={self.first_spill_slot!r}")
            parts.append(f"salign={self.salign!r}")
            parts.append(f"vararg={self.vararg!r}")
            parts.append(f"dynalloc={self.dynalloc!r}")
            parts.append(f"leaf={self.leaf!r}")
            parts.append(f"name={self.name!r}")
            parts.append(f"lnk={self.lnk!r}")
            if (s := __dc_gen__short_repr__(self.cold_sites)) is not None:
                parts.append(f"cold_sites={s}")
            parts.append(f"tmp_counter={self.tmp_counter!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='11e7342905d2cc2784782d50a7092ac7345af9f1',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('r', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), "
            "(('w', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('m_lo', True, Tr"
            "ue, None, True, False, 'u32', False, None), 'instance', 'value', False), (('m_hi', True, True, None, True,"
            " False, 'u32', False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, F"
            "alse), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Hint'),
    ),
)
def _process_dataclass__11e7342905d2cc2784782d50a7092ac7345af9f1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__m_hi__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__m_lo__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__r__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__w__ = __dc_gen__spec__.fields[1].default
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
                    self.r == other.r and
                    self.w == other.w and
                    self.m_lo == other.m_lo and
                    self.m_hi == other.m_hi
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            r=__dc_gen__init__default__r__,
            w=__dc_gen__init__default__w__,
            m_lo=__dc_gen__init__default__m_lo__,
            m_hi=__dc_gen__init__default__m_hi__,
        ):
            self.r = r
            self.w = w
            self.m_lo = m_lo
            self.m_hi = m_hi

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'r',
                'w',
                'm_lo',
                'm_hi',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"r={self.r!r}, "
                f"w={self.w!r}, "
                f"m_lo={self.m_lo!r}, "
                f"m_hi={self.m_hi!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9f032d8bbdc1b187c8b06e30d05d219d3a6616c5',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('op', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False),"
            " (('cls', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('to', True, T"
            "rue, None, True, False, 'u32', False, None), 'instance', 'value', False), (('arg0', True, True, None, True"
            ", False, 'u32', False, None), 'instance', 'value', False), (('arg1', True, True, None, True, False, 'u32',"
            " False, None), 'instance', 'value', False), (('iid', True, True, None, True, False, 'i32', False, None), '"
            "instance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False),"
            " (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Ins'),
    ),
)
def _process_dataclass__9f032d8bbdc1b187c8b06e30d05d219d3a6616c5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__arg0__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__arg1__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__iid__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__op__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__to__ = __dc_gen__spec__.fields[2].default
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
                    self.op == other.op and
                    self.cls == other.cls and
                    self.to == other.to and
                    self.arg0 == other.arg0 and
                    self.arg1 == other.arg1 and
                    self.iid == other.iid
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            op=__dc_gen__init__default__op__,
            cls=__dc_gen__init__default__cls__,
            to=__dc_gen__init__default__to__,
            arg0=__dc_gen__init__default__arg0__,
            arg1=__dc_gen__init__default__arg1__,
            iid=__dc_gen__init__default__iid__,
        ):
            self.op = op
            self.cls = cls
            self.to = to
            self.arg0 = arg0
            self.arg1 = arg1
            self.iid = iid

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'op',
                'cls',
                'to',
                'arg0',
                'arg1',
                'iid',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"op={self.op!r}, "
                f"cls={self.cls!r}, "
                f"to={self.to!r}, "
                f"arg0={self.arg0!r}, "
                f"arg1={self.arg1!r}, "
                f"iid={self.iid!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='107d7ddda5a04ddd9c46182830aa768e132bdb06',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('type', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False"
            "), (('arg', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('bit', True"
            ", True, None, True, False, 'i32', False, None), 'instance', 'value', False)), False), ((False,), (), ('set"
            "_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Jmp'),
    ),
)
def _process_dataclass__107d7ddda5a04ddd9c46182830aa768e132bdb06():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__arg__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__bit__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[0].default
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
                    self.type == other.type and
                    self.arg == other.arg and
                    self.bit == other.bit
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            type=__dc_gen__init__default__type__,
            arg=__dc_gen__init__default__arg__,
            bit=__dc_gen__init__default__bit__,
        ):
            self.type = type
            self.arg = arg
            self.bit = bit

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type',
                'arg',
                'bit',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type={self.type!r}, "
                f"arg={self.arg!r}, "
                f"bit={self.bit!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4f0295558ed056b691aa6588d58d378d83841e64',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, 'auto', False, False, False, Fal"
            "se, False, False), ((('export', True, True, None, True, False, None, False, None), 'instance', 'value', Fa"
            "lse), (('thread', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('commo"
            "n', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('align', True, True,"
            " None, True, False, 'i32', False, None), 'instance', 'value', False), (('sec', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'value', False), (('secf', True, True, None, True, False, None, False,"
            " None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False"
            ", False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Lnk'),
    ),
)
def _process_dataclass__4f0295558ed056b691aa6588d58d378d83841e64():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__align__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__common__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__export__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__sec__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__secf__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__thread__ = __dc_gen__spec__.fields[1].default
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
                    self.export == other.export and
                    self.thread == other.thread and
                    self.common == other.common and
                    self.align == other.align and
                    self.sec == other.sec and
                    self.secf == other.secf
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            export=__dc_gen__init__default__export__,
            thread=__dc_gen__init__default__thread__,
            common=__dc_gen__init__default__common__,
            align=__dc_gen__init__default__align__,
            sec=__dc_gen__init__default__sec__,
            secf=__dc_gen__init__default__secf__,
        ):
            self.export = export
            self.thread = thread
            self.common = common
            self.align = align
            self.sec = sec
            self.secf = secf

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'export',
                'thread',
                'common',
                'align',
                'sec',
                'secf',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"export={self.export!r}, "
                f"thread={self.thread!r}, "
                f"common={self.common!r}, "
                f"align={self.align!r}, "
                f"sec={self.sec!r}, "
                f"secf={self.secf!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3f84d17ce55bfa2f0af5da5569fa693fbda84b2c',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('n', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), "
            "(('nl', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('nr', True, Tru"
            "e, None, True, False, 'i32', False, None), 'instance', 'value', False), (('l', True, True, None, True, Fal"
            "se, 'u32', False, None), 'instance', 'value', False), (('r', True, True, None, True, False, 'u32', False, "
            "None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False,"
            " False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Num'),
    ),
)
def _process_dataclass__3f84d17ce55bfa2f0af5da5569fa693fbda84b2c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__l__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__n__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__nl__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__nr__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__r__ = __dc_gen__spec__.fields[4].default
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
                    self.nl == other.nl and
                    self.nr == other.nr and
                    self.l == other.l and
                    self.r == other.r
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            n=__dc_gen__init__default__n__,
            nl=__dc_gen__init__default__nl__,
            nr=__dc_gen__init__default__nr__,
            l=__dc_gen__init__default__l__,
            r=__dc_gen__init__default__r__,
        ):
            self.n = n
            self.nl = nl
            self.nr = nr
            self.l = l
            self.r = r

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'n',
                'nl',
                'nr',
                'l',
                'r',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"n={self.n!r}, "
                f"nl={self.nl!r}, "
                f"nr={self.nr!r}, "
                f"l={self.l!r}, "
                f"r={self.r!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='337efb5ad3d610832e0fb8d442c58f23f1591ac9',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('argcls', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('canf"
            "old', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('hasid', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'value', False), (('idval', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False), (('commutes', True, True, None, True, False, None,"
            " False, None), 'instance', 'value', False), (('assoc', True, True, None, True, False, None, False, None), "
            "'instance', 'value', False), (('idemp', True, True, None, True, False, None, False, None), 'instance', 'va"
            "lue', False), (('cmpeqwl', True, True, None, True, False, None, False, None), 'instance', 'value', False),"
            " (('cmplgtewl', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('eqval',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False), (('pinned', True, True, N"
            "one, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Op'),
    ),
)
def _process_dataclass__337efb5ad3d610832e0fb8d442c58f23f1591ac9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__assoc__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__canfold__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__cmpeqwl__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__cmplgtewl__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__commutes__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__eqval__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__hasid__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__idemp__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__idval__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__pinned__ = __dc_gen__spec__.fields[11].default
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
                    self.argcls == other.argcls and
                    self.canfold == other.canfold and
                    self.hasid == other.hasid and
                    self.idval == other.idval and
                    self.commutes == other.commutes and
                    self.assoc == other.assoc and
                    self.idemp == other.idemp and
                    self.cmpeqwl == other.cmpeqwl and
                    self.cmplgtewl == other.cmplgtewl and
                    self.eqval == other.eqval and
                    self.pinned == other.pinned
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'argcls', 'canfold', 'hasid', 'idval', 'commutes', 'assoc', 'idemp', 'cmpeqwl', 'cmplgtewl', 'eqval', 'pinned'))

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
                self.argcls,
                self.canfold,
                self.hasid,
                self.idval,
                self.commutes,
                self.assoc,
                self.idemp,
                self.cmpeqwl,
                self.cmplgtewl,
                self.eqval,
                self.pinned,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            argcls,
            canfold=__dc_gen__init__default__canfold__,
            hasid=__dc_gen__init__default__hasid__,
            idval=__dc_gen__init__default__idval__,
            commutes=__dc_gen__init__default__commutes__,
            assoc=__dc_gen__init__default__assoc__,
            idemp=__dc_gen__init__default__idemp__,
            cmpeqwl=__dc_gen__init__default__cmpeqwl__,
            cmplgtewl=__dc_gen__init__default__cmplgtewl__,
            eqval=__dc_gen__init__default__eqval__,
            pinned=__dc_gen__init__default__pinned__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'argcls', argcls)
            __dc_gen__object_setattr__(self, 'canfold', canfold)
            __dc_gen__object_setattr__(self, 'hasid', hasid)
            __dc_gen__object_setattr__(self, 'idval', idval)
            __dc_gen__object_setattr__(self, 'commutes', commutes)
            __dc_gen__object_setattr__(self, 'assoc', assoc)
            __dc_gen__object_setattr__(self, 'idemp', idemp)
            __dc_gen__object_setattr__(self, 'cmpeqwl', cmpeqwl)
            __dc_gen__object_setattr__(self, 'cmplgtewl', cmplgtewl)
            __dc_gen__object_setattr__(self, 'eqval', eqval)
            __dc_gen__object_setattr__(self, 'pinned', pinned)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'argcls',
                'canfold',
                'hasid',
                'idval',
                'commutes',
                'assoc',
                'idemp',
                'cmpeqwl',
                'cmplgtewl',
                'eqval',
                'pinned',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"argcls={self.argcls!r}, "
                f"canfold={self.canfold!r}, "
                f"hasid={self.hasid!r}, "
                f"idval={self.idval!r}, "
                f"commutes={self.commutes!r}, "
                f"assoc={self.assoc!r}, "
                f"idemp={self.idemp!r}, "
                f"cmpeqwl={self.cmpeqwl!r}, "
                f"cmplgtewl={self.cmplgtewl!r}, "
                f"eqval={self.eqval!r}, "
                f"pinned={self.pinned!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e59a7c0aed812cc46ca94cc930f4975da01e2f1f',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('to', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False),"
            " (('cls', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('visit', True"
            ", True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('arg', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'factory', 'short'), (('blk', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'factory', 'short'), (('link', True, True, None, True, False, None, False, N"
            "one), 'instance', 'value', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), False"
            ", False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Phi'),
    ),
)
def _process_dataclass__e59a7c0aed812cc46ca94cc930f4975da01e2f1f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__link__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__to__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__visit__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__factory__arg__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__blk__ = __dc_gen__spec__.fields[4].default_factory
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
                    self.to == other.to and
                    self.cls == other.cls and
                    self.visit == other.visit and
                    self.arg == other.arg and
                    self.blk == other.blk and
                    self.link == other.link
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            to=__dc_gen__init__default__to__,
            cls=__dc_gen__init__default__cls__,
            visit=__dc_gen__init__default__visit__,
            arg=__dc_gen__HAS_DEFAULT_FACTORY__,
            blk=__dc_gen__HAS_DEFAULT_FACTORY__,
            link=__dc_gen__init__default__link__,
        ):
            self.to = to
            self.cls = cls
            self.visit = visit
            self.arg = __dc_gen__init__factory__arg__() if arg is __dc_gen__HAS_DEFAULT_FACTORY__ else arg
            self.blk = __dc_gen__init__factory__blk__() if blk is __dc_gen__HAS_DEFAULT_FACTORY__ else blk
            self.link = link

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'to',
                'cls',
                'visit',
                'arg',
                'blk',
                'link',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"to={self.to!r}")
            parts.append(f"cls={self.cls!r}")
            parts.append(f"visit={self.visit!r}")
            if (s := __dc_gen__short_repr__(self.arg)) is not None:
                parts.append(f"arg={s}")
            if (s := __dc_gen__short_repr__(self.blk)) is not None:
                parts.append(f"blk={s}")
            if (s := __dc_gen__short_repr__(self.link)) is not None:
                parts.append(f"link={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='706829be0ab53ce02367ecaec9f14ab47002f47a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, True, True, False, False, False, "
            "False, False), ((('type', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False),"
            " (('id', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False)), False), ((False"
            ",), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Sym'),
    ),
)
def _process_dataclass__706829be0ab53ce02367ecaec9f14ab47002f47a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__id__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[0].default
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
                    self.type == other.type and
                    self.id == other.id
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('type', 'id'))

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
            try:
                return self.__dc_gen__cached_hash__
            except AttributeError:
                pass
            h = hash((
                self.type,
                self.id,
            ))
            __dc_gen__object_setattr__(self, '__dc_gen__cached_hash__', h)
            return h

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            type=__dc_gen__init__default__type__,
            id=__dc_gen__init__default__id__,
        ):
            __dc_gen__object_setattr__(self, 'type', type)
            __dc_gen__object_setattr__(self, 'id', id)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type',
                'id',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type={self.type!r}, "
                f"id={self.id!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3eff3eda522ed618b4d2c5986438cb1624f13590',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('apple', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('windows',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False), (('gpr0', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False), (('ngpr', True, True, None, True, False, "
            "None, False, None), 'instance', 'value', False), (('fpr0', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', False), (('nfpr', True, True, None, True, False, None, False, None), 'instance', "
            "'value', False), (('rglob', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ", (('nrglob', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('coldcall_"
            "clobber', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('rsave', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('nrsave', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'value', False), (('retregs', True, True, None, True, False, N"
            "one, False, None), 'instance', 'value', False), (('argregs', True, True, None, True, False, None, False, N"
            "one), 'instance', 'value', False), (('callclobber', True, True, None, True, False, None, False, None), 'in"
            "stance', 'value', False), (('memargs', True, True, None, True, False, None, False, None), 'instance', 'val"
            "ue', False), (('abi0', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('"
            "abi1', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('isel', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'value', False), (('emitfn', True, True, None, True,"
            " False, None, False, None), 'instance', 'value', False), (('emitfin', True, True, None, True, False, None,"
            " False, None), 'instance', 'value', False), (('asmemitfn', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', False), (('asloc', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False), (('assym', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('cansel', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('lse', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', False), (('popcnt', True, True, None"
            ", True, False, None, False, None), 'instance', 'value', False), (('avx2', True, True, None, True, False, N"
            "one, False, None), 'instance', 'value', False), (('two_addr', True, True, None, True, False, None, False, "
            "None), 'instance', 'value', False), (('has_scaled_lea', True, True, None, True, False, None, False, None),"
            " 'instance', 'value', False), (('isel_needs_use_lists', True, True, None, True, False, None, False, None),"
            " 'instance', 'value', False), (('prefer_high_slots', True, True, None, True, False, None, False, None), 'i"
            "nstance', 'value', False), (('scaled_mem_offsets', True, True, None, True, False, None, False, None), 'ins"
            "tance', 'value', False), (('has_rotate', True, True, None, True, False, None, False, None), 'instance', 'v"
            "alue', False), (('vbytes', True, True, None, True, False, None, False, None), 'instance', 'value', False),"
            " (('vsave_full', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('has_vm"
            "ulw', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), "
            "(), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Target'),
    ),
)
def _process_dataclass__3eff3eda522ed618b4d2c5986438cb1624f13590():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__abi0__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__abi1__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__apple__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__argregs__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__asloc__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__asmemitfn__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__assym__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__default__avx2__ = __dc_gen__spec__.fields[27].default
        __dc_gen__init__default__callclobber__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__cansel__ = __dc_gen__spec__.fields[24].default
        __dc_gen__init__default__coldcall_clobber__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__emitfin__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__emitfn__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__fpr0__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__gpr0__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__has_rotate__ = __dc_gen__spec__.fields[33].default
        __dc_gen__init__default__has_scaled_lea__ = __dc_gen__spec__.fields[29].default
        __dc_gen__init__default__has_vmulw__ = __dc_gen__spec__.fields[36].default
        __dc_gen__init__default__isel__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__isel_needs_use_lists__ = __dc_gen__spec__.fields[30].default
        __dc_gen__init__default__lse__ = __dc_gen__spec__.fields[25].default
        __dc_gen__init__default__memargs__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__nfpr__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__ngpr__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__nrglob__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__nrsave__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__popcnt__ = __dc_gen__spec__.fields[26].default
        __dc_gen__init__default__prefer_high_slots__ = __dc_gen__spec__.fields[31].default
        __dc_gen__init__default__retregs__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__rglob__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__rsave__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__scaled_mem_offsets__ = __dc_gen__spec__.fields[32].default
        __dc_gen__init__default__two_addr__ = __dc_gen__spec__.fields[28].default
        __dc_gen__init__default__vbytes__ = __dc_gen__spec__.fields[34].default
        __dc_gen__init__default__vsave_full__ = __dc_gen__spec__.fields[35].default
        __dc_gen__init__default__windows__ = __dc_gen__spec__.fields[2].default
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
                    self.apple == other.apple and
                    self.windows == other.windows and
                    self.gpr0 == other.gpr0 and
                    self.ngpr == other.ngpr and
                    self.fpr0 == other.fpr0 and
                    self.nfpr == other.nfpr and
                    self.rglob == other.rglob and
                    self.nrglob == other.nrglob and
                    self.coldcall_clobber == other.coldcall_clobber and
                    self.rsave == other.rsave and
                    self.nrsave == other.nrsave and
                    self.retregs == other.retregs and
                    self.argregs == other.argregs and
                    self.callclobber == other.callclobber and
                    self.memargs == other.memargs and
                    self.abi0 == other.abi0 and
                    self.abi1 == other.abi1 and
                    self.isel == other.isel and
                    self.emitfn == other.emitfn and
                    self.emitfin == other.emitfin and
                    self.asmemitfn == other.asmemitfn and
                    self.asloc == other.asloc and
                    self.assym == other.assym and
                    self.cansel == other.cansel and
                    self.lse == other.lse and
                    self.popcnt == other.popcnt and
                    self.avx2 == other.avx2 and
                    self.two_addr == other.two_addr and
                    self.has_scaled_lea == other.has_scaled_lea and
                    self.isel_needs_use_lists == other.isel_needs_use_lists and
                    self.prefer_high_slots == other.prefer_high_slots and
                    self.scaled_mem_offsets == other.scaled_mem_offsets and
                    self.has_rotate == other.has_rotate and
                    self.vbytes == other.vbytes and
                    self.vsave_full == other.vsave_full and
                    self.has_vmulw == other.has_vmulw
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'apple', 'windows', 'gpr0', 'ngpr', 'fpr0', 'nfpr', 'rglob', 'nrglob', 'coldcall_clobber', 'rsave', 'nrsave', 'retregs', 'argregs', 'callclobber', 'memargs', 'abi0', 'abi1', 'isel', 'emitfn', 'emitfin', 'asmemitfn', 'asloc', 'assym', 'cansel', 'lse', 'popcnt', 'avx2', 'two_addr', 'has_scaled_lea', 'isel_needs_use_lists', 'prefer_high_slots', 'scaled_mem_offsets', 'has_rotate', 'vbytes', 'vsave_full', 'has_vmulw'))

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
                self.apple,
                self.windows,
                self.gpr0,
                self.ngpr,
                self.fpr0,
                self.nfpr,
                self.rglob,
                self.nrglob,
                self.coldcall_clobber,
                self.rsave,
                self.nrsave,
                self.retregs,
                self.argregs,
                self.callclobber,
                self.memargs,
                self.abi0,
                self.abi1,
                self.isel,
                self.emitfn,
                self.emitfin,
                self.asmemitfn,
                self.asloc,
                self.assym,
                self.cansel,
                self.lse,
                self.popcnt,
                self.avx2,
                self.two_addr,
                self.has_scaled_lea,
                self.isel_needs_use_lists,
                self.prefer_high_slots,
                self.scaled_mem_offsets,
                self.has_rotate,
                self.vbytes,
                self.vsave_full,
                self.has_vmulw,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            apple=__dc_gen__init__default__apple__,
            windows=__dc_gen__init__default__windows__,
            gpr0=__dc_gen__init__default__gpr0__,
            ngpr=__dc_gen__init__default__ngpr__,
            fpr0=__dc_gen__init__default__fpr0__,
            nfpr=__dc_gen__init__default__nfpr__,
            rglob=__dc_gen__init__default__rglob__,
            nrglob=__dc_gen__init__default__nrglob__,
            coldcall_clobber=__dc_gen__init__default__coldcall_clobber__,
            rsave=__dc_gen__init__default__rsave__,
            nrsave=__dc_gen__init__default__nrsave__,
            retregs=__dc_gen__init__default__retregs__,
            argregs=__dc_gen__init__default__argregs__,
            callclobber=__dc_gen__init__default__callclobber__,
            memargs=__dc_gen__init__default__memargs__,
            abi0=__dc_gen__init__default__abi0__,
            abi1=__dc_gen__init__default__abi1__,
            isel=__dc_gen__init__default__isel__,
            emitfn=__dc_gen__init__default__emitfn__,
            emitfin=__dc_gen__init__default__emitfin__,
            asmemitfn=__dc_gen__init__default__asmemitfn__,
            asloc=__dc_gen__init__default__asloc__,
            assym=__dc_gen__init__default__assym__,
            cansel=__dc_gen__init__default__cansel__,
            lse=__dc_gen__init__default__lse__,
            popcnt=__dc_gen__init__default__popcnt__,
            avx2=__dc_gen__init__default__avx2__,
            two_addr=__dc_gen__init__default__two_addr__,
            has_scaled_lea=__dc_gen__init__default__has_scaled_lea__,
            isel_needs_use_lists=__dc_gen__init__default__isel_needs_use_lists__,
            prefer_high_slots=__dc_gen__init__default__prefer_high_slots__,
            scaled_mem_offsets=__dc_gen__init__default__scaled_mem_offsets__,
            has_rotate=__dc_gen__init__default__has_rotate__,
            vbytes=__dc_gen__init__default__vbytes__,
            vsave_full=__dc_gen__init__default__vsave_full__,
            has_vmulw=__dc_gen__init__default__has_vmulw__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'apple', apple)
            __dc_gen__object_setattr__(self, 'windows', windows)
            __dc_gen__object_setattr__(self, 'gpr0', gpr0)
            __dc_gen__object_setattr__(self, 'ngpr', ngpr)
            __dc_gen__object_setattr__(self, 'fpr0', fpr0)
            __dc_gen__object_setattr__(self, 'nfpr', nfpr)
            __dc_gen__object_setattr__(self, 'rglob', rglob)
            __dc_gen__object_setattr__(self, 'nrglob', nrglob)
            __dc_gen__object_setattr__(self, 'coldcall_clobber', coldcall_clobber)
            __dc_gen__object_setattr__(self, 'rsave', rsave)
            __dc_gen__object_setattr__(self, 'nrsave', nrsave)
            __dc_gen__object_setattr__(self, 'retregs', retregs)
            __dc_gen__object_setattr__(self, 'argregs', argregs)
            __dc_gen__object_setattr__(self, 'callclobber', callclobber)
            __dc_gen__object_setattr__(self, 'memargs', memargs)
            __dc_gen__object_setattr__(self, 'abi0', abi0)
            __dc_gen__object_setattr__(self, 'abi1', abi1)
            __dc_gen__object_setattr__(self, 'isel', isel)
            __dc_gen__object_setattr__(self, 'emitfn', emitfn)
            __dc_gen__object_setattr__(self, 'emitfin', emitfin)
            __dc_gen__object_setattr__(self, 'asmemitfn', asmemitfn)
            __dc_gen__object_setattr__(self, 'asloc', asloc)
            __dc_gen__object_setattr__(self, 'assym', assym)
            __dc_gen__object_setattr__(self, 'cansel', cansel)
            __dc_gen__object_setattr__(self, 'lse', lse)
            __dc_gen__object_setattr__(self, 'popcnt', popcnt)
            __dc_gen__object_setattr__(self, 'avx2', avx2)
            __dc_gen__object_setattr__(self, 'two_addr', two_addr)
            __dc_gen__object_setattr__(self, 'has_scaled_lea', has_scaled_lea)
            __dc_gen__object_setattr__(self, 'isel_needs_use_lists', isel_needs_use_lists)
            __dc_gen__object_setattr__(self, 'prefer_high_slots', prefer_high_slots)
            __dc_gen__object_setattr__(self, 'scaled_mem_offsets', scaled_mem_offsets)
            __dc_gen__object_setattr__(self, 'has_rotate', has_rotate)
            __dc_gen__object_setattr__(self, 'vbytes', vbytes)
            __dc_gen__object_setattr__(self, 'vsave_full', vsave_full)
            __dc_gen__object_setattr__(self, 'has_vmulw', has_vmulw)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'apple',
                'windows',
                'gpr0',
                'ngpr',
                'fpr0',
                'nfpr',
                'rglob',
                'nrglob',
                'coldcall_clobber',
                'rsave',
                'nrsave',
                'retregs',
                'argregs',
                'callclobber',
                'memargs',
                'abi0',
                'abi1',
                'isel',
                'emitfn',
                'emitfin',
                'asmemitfn',
                'asloc',
                'assym',
                'cansel',
                'lse',
                'popcnt',
                'avx2',
                'two_addr',
                'has_scaled_lea',
                'isel_needs_use_lists',
                'prefer_high_slots',
                'scaled_mem_offsets',
                'has_rotate',
                'vbytes',
                'vsave_full',
                'has_vmulw',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"apple={self.apple!r}, "
                f"windows={self.windows!r}, "
                f"gpr0={self.gpr0!r}, "
                f"ngpr={self.ngpr!r}, "
                f"fpr0={self.fpr0!r}, "
                f"nfpr={self.nfpr!r}, "
                f"rglob={self.rglob!r}, "
                f"nrglob={self.nrglob!r}, "
                f"coldcall_clobber={self.coldcall_clobber!r}, "
                f"rsave={self.rsave!r}, "
                f"nrsave={self.nrsave!r}, "
                f"retregs={self.retregs!r}, "
                f"argregs={self.argregs!r}, "
                f"callclobber={self.callclobber!r}, "
                f"memargs={self.memargs!r}, "
                f"abi0={self.abi0!r}, "
                f"abi1={self.abi1!r}, "
                f"isel={self.isel!r}, "
                f"emitfn={self.emitfn!r}, "
                f"emitfin={self.emitfin!r}, "
                f"asmemitfn={self.asmemitfn!r}, "
                f"asloc={self.asloc!r}, "
                f"assym={self.assym!r}, "
                f"cansel={self.cansel!r}, "
                f"lse={self.lse!r}, "
                f"popcnt={self.popcnt!r}, "
                f"avx2={self.avx2!r}, "
                f"two_addr={self.two_addr!r}, "
                f"has_scaled_lea={self.has_scaled_lea!r}, "
                f"isel_needs_use_lists={self.isel_needs_use_lists!r}, "
                f"prefer_high_slots={self.prefer_high_slots!r}, "
                f"scaled_mem_offsets={self.scaled_mem_offsets!r}, "
                f"has_rotate={self.has_rotate!r}, "
                f"vbytes={self.vbytes!r}, "
                f"vsave_full={self.vsave_full!r}, "
                f"has_vmulw={self.has_vmulw!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9db21c887d2f6f9bce28970b6b79f9cf687ae4e1',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ", (('def_', True, True, None, True, False, None, False, None), 'instance', 'value', 'or_none'), (('use_off"
            "', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('use_cap', True, Tru"
            "e, None, True, False, 'i32', False, None), 'instance', 'value', False), (('ndef', True, True, None, True, "
            "False, 'i32', False, None), 'instance', 'value', False), (('nuse', True, True, None, True, False, 'i32', F"
            "alse, None), 'instance', 'value', False), (('bid', True, True, None, True, False, 'i32', False, None), 'in"
            "stance', 'value', False), (('cost', True, True, None, True, False, 'u32', False, None), 'instance', 'value"
            "', False), (('slot', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('c"
            "ls', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('phi', True, True,"
            " None, True, False, 'i32', False, None), 'instance', 'value', False), (('width', True, True, None, True, F"
            "alse, 'i32', False, None), 'instance', 'value', False), (('visit', True, True, None, True, False, 'i32', F"
            "alse, None), 'instance', 'value', False), (('gcmbid', True, True, None, True, False, 'i32', False, None), "
            "'instance', 'value', False), (('hint_r', True, True, None, True, False, 'i32', False, None), 'instance', '"
            "value', False), (('hint_w', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False"
            "), (('hint_m_lo', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('hint"
            "_m_hi', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('alias_type', T"
            "rue, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('alias_base', True, True"
            ", None, True, False, 'i32', False, None), 'instance', 'value', False), (('alias_offset', True, True, None,"
            " True, False, 'i64', False, None), 'instance', 'value', False), (('alias_sym', True, True, None, True, Fal"
            "se, None, True, None), 'instance', 'value', False), (('alias_loc_sz', True, True, None, True, False, 'i32'"
            ", False, None), 'instance', 'value', False), (('alias_loc_m_lo', True, True, None, True, False, 'u32', Fal"
            "se, None), 'instance', 'value', False), (('alias_loc_m_hi', True, True, None, True, False, 'u32', False, N"
            "one), 'instance', 'value', False), (('alias_slot', True, True, None, True, False, 'i32', False, None), 'in"
            "stance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((('alias_sym', 'alias_sy"
            "m', (('__dc_gen__inline__alias_sym__type__', 'type', '0'), ('__dc_gen__inline__alias_sym__id__', 'id', '0'"
            ")), ('alias_sym', (('type', False, '__dc_gen__inline__alias_sym__type__', None), ('id', False, '__dc_gen__"
            "inline__alias_sym__id__', None)), None), ('__dc_gen__inline__alias_sym__type__', '__dc_gen__inline__alias_"
            "sym__id__'), (('__dc_gen__inline__alias_sym__type__', '__dc_gen__inline__alias_sym__id__'), None), None, F"
            "alse, None, True),), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Tmp'),
    ),
)
def _process_dataclass__9db21c887d2f6f9bce28970b6b79f9cf687ae4e1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__alias_base__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__alias_loc_m_hi__ = __dc_gen__spec__.fields[24].default
        __dc_gen__init__default__alias_loc_m_lo__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__default__alias_loc_sz__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__alias_offset__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__alias_slot__ = __dc_gen__spec__.fields[25].default
        __dc_gen__init__default__alias_sym__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__alias_type__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__bid__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__cost__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__def___ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__gcmbid__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__hint_m_hi__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__hint_m_lo__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__hint_r__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__hint_w__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__name__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__ndef__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__nuse__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__phi__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__slot__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__use_cap__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__use_off__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__visit__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__width__ = __dc_gen__spec__.fields[11].default
        __dc_gen__inline__cls__alias_sym__ = __dc_gen__ctx__['paal.utils.dataclasses.inline.planning.InlinePlans']['alias_sym'].cls_locals['alias_sym']
        __dc_gen__TypeError__ = __dc_gen__globals__['__dc_gen__TypeError__']
        __dc_gen__property__ = __dc_gen__globals__['__dc_gen__property__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__type__ = __dc_gen__globals__['__dc_gen__type__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.name == other.name and
                    self.def_ == other.def_ and
                    self.use_off == other.use_off and
                    self.use_cap == other.use_cap and
                    self.ndef == other.ndef and
                    self.nuse == other.nuse and
                    self.bid == other.bid and
                    self.cost == other.cost and
                    self.slot == other.slot and
                    self.cls == other.cls and
                    self.phi == other.phi and
                    self.width == other.width and
                    self.visit == other.visit and
                    self.gcmbid == other.gcmbid and
                    self.hint_r == other.hint_r and
                    self.hint_w == other.hint_w and
                    self.hint_m_lo == other.hint_m_lo and
                    self.hint_m_hi == other.hint_m_hi and
                    self.alias_type == other.alias_type and
                    self.alias_base == other.alias_base and
                    self.alias_offset == other.alias_offset and
                    self.__dc_gen__inline__alias_sym__type__ == other.__dc_gen__inline__alias_sym__type__ and
                    self.__dc_gen__inline__alias_sym__id__ == other.__dc_gen__inline__alias_sym__id__ and
                    self.alias_loc_sz == other.alias_loc_sz and
                    self.alias_loc_m_lo == other.alias_loc_m_lo and
                    self.alias_loc_m_hi == other.alias_loc_m_hi and
                    self.alias_slot == other.alias_slot
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name=__dc_gen__init__default__name__,
            def_=__dc_gen__init__default__def___,
            use_off=__dc_gen__init__default__use_off__,
            use_cap=__dc_gen__init__default__use_cap__,
            ndef=__dc_gen__init__default__ndef__,
            nuse=__dc_gen__init__default__nuse__,
            bid=__dc_gen__init__default__bid__,
            cost=__dc_gen__init__default__cost__,
            slot=__dc_gen__init__default__slot__,
            cls=__dc_gen__init__default__cls__,
            phi=__dc_gen__init__default__phi__,
            width=__dc_gen__init__default__width__,
            visit=__dc_gen__init__default__visit__,
            gcmbid=__dc_gen__init__default__gcmbid__,
            hint_r=__dc_gen__init__default__hint_r__,
            hint_w=__dc_gen__init__default__hint_w__,
            hint_m_lo=__dc_gen__init__default__hint_m_lo__,
            hint_m_hi=__dc_gen__init__default__hint_m_hi__,
            alias_type=__dc_gen__init__default__alias_type__,
            alias_base=__dc_gen__init__default__alias_base__,
            alias_offset=__dc_gen__init__default__alias_offset__,
            alias_sym=__dc_gen__init__default__alias_sym__,
            alias_loc_sz=__dc_gen__init__default__alias_loc_sz__,
            alias_loc_m_lo=__dc_gen__init__default__alias_loc_m_lo__,
            alias_loc_m_hi=__dc_gen__init__default__alias_loc_m_hi__,
            alias_slot=__dc_gen__init__default__alias_slot__,
        ):
            self.name = name
            self.def_ = def_
            self.use_off = use_off
            self.use_cap = use_cap
            self.ndef = ndef
            self.nuse = nuse
            self.bid = bid
            self.cost = cost
            self.slot = slot
            self.cls = cls
            self.phi = phi
            self.width = width
            self.visit = visit
            self.gcmbid = gcmbid
            self.hint_r = hint_r
            self.hint_w = hint_w
            self.hint_m_lo = hint_m_lo
            self.hint_m_hi = hint_m_hi
            self.alias_type = alias_type
            self.alias_base = alias_base
            self.alias_offset = alias_offset
            if __dc_gen__type__(alias_sym) is not __dc_gen__inline__cls__alias_sym__:
                raise __dc_gen__TypeError__(f"expected {__dc_gen__inline__cls__alias_sym__.__qualname__}, got {__dc_gen__type__(alias_sym).__qualname__}")
            self.__dc_gen__inline__alias_sym__type__ = alias_sym.type
            self.__dc_gen__inline__alias_sym__id__ = alias_sym.id
            self.alias_loc_sz = alias_loc_sz
            self.alias_loc_m_lo = alias_loc_m_lo
            self.alias_loc_m_hi = alias_loc_m_hi
            self.alias_slot = alias_slot

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'def_',
                'use_off',
                'use_cap',
                'ndef',
                'nuse',
                'bid',
                'cost',
                'slot',
                'cls',
                'phi',
                'width',
                'visit',
                'gcmbid',
                'hint_r',
                'hint_w',
                'hint_m_lo',
                'hint_m_hi',
                'alias_type',
                'alias_base',
                'alias_offset',
                'alias_sym',
                'alias_loc_sz',
                'alias_loc_m_lo',
                'alias_loc_m_hi',
                'alias_slot',
            ),
            return_type=None,
        )

        def __dc_gen__property__alias_sym__():
            @__dc_gen__property__
            def alias_sym(self):
                return __dc_gen__inline__cls__alias_sym__(
                    self.__dc_gen__inline__alias_sym__type__,
                    self.__dc_gen__inline__alias_sym__id__,
                )

            @alias_sym.setter
            def alias_sym(
                self,
                value,
            ):
                if __dc_gen__type__(value) is not __dc_gen__inline__cls__alias_sym__:
                    raise __dc_gen__TypeError__(f"expected {__dc_gen__inline__cls__alias_sym__.__qualname__}, got {__dc_gen__type__(value).__qualname__}")
                self.__dc_gen__inline__alias_sym__type__ = value.type
                self.__dc_gen__inline__alias_sym__id__ = value.id

            return alias_sym

        __dc_gen__set_cls_attr__(__class__, 'alias_sym', __dc_gen__property__alias_sym__(), 'replace', set_qualname=True)

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"name={self.name!r}")
            if (v := self.def_) is not None:
                parts.append(f"def_={v!r}")
            parts.append(f"use_off={self.use_off!r}")
            parts.append(f"use_cap={self.use_cap!r}")
            parts.append(f"ndef={self.ndef!r}")
            parts.append(f"nuse={self.nuse!r}")
            parts.append(f"bid={self.bid!r}")
            parts.append(f"cost={self.cost!r}")
            parts.append(f"slot={self.slot!r}")
            parts.append(f"cls={self.cls!r}")
            parts.append(f"phi={self.phi!r}")
            parts.append(f"width={self.width!r}")
            parts.append(f"visit={self.visit!r}")
            parts.append(f"gcmbid={self.gcmbid!r}")
            parts.append(f"hint_r={self.hint_r!r}")
            parts.append(f"hint_w={self.hint_w!r}")
            parts.append(f"hint_m_lo={self.hint_m_lo!r}")
            parts.append(f"hint_m_hi={self.hint_m_hi!r}")
            parts.append(f"alias_type={self.alias_type!r}")
            parts.append(f"alias_base={self.alias_base!r}")
            parts.append(f"alias_offset={self.alias_offset!r}")
            parts.append(f"alias_sym={self.alias_sym!r}")
            parts.append(f"alias_loc_sz={self.alias_loc_sz!r}")
            parts.append(f"alias_loc_m_lo={self.alias_loc_m_lo!r}")
            parts.append(f"alias_loc_m_hi={self.alias_loc_m_hi!r}")
            parts.append(f"alias_slot={self.alias_slot!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4430daedc3149e57991bca780a48b5c589405db8',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, 'auto', False, False, False, Fal"
            "se, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e), (('isdark', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('isunion"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('align', True, True, "
            "None, True, False, None, False, None), 'instance', 'value', False), (('size', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False), (('fields', True, True, None, True, False, None, False"
            ", None), 'instance', 'factory', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), "
            "False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Typ'),
    ),
)
def _process_dataclass__4430daedc3149e57991bca780a48b5c589405db8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__align__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__isdark__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__isunion__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__name__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__size__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__factory__fields__ = __dc_gen__spec__.fields[5].default_factory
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
                    self.isdark == other.isdark and
                    self.isunion == other.isunion and
                    self.align == other.align and
                    self.size == other.size and
                    self.fields == other.fields
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name=__dc_gen__init__default__name__,
            isdark=__dc_gen__init__default__isdark__,
            isunion=__dc_gen__init__default__isunion__,
            align=__dc_gen__init__default__align__,
            size=__dc_gen__init__default__size__,
            fields=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.name = name
            self.isdark = isdark
            self.isunion = isunion
            self.align = align
            self.size = size
            self.fields = __dc_gen__init__factory__fields__() if fields is __dc_gen__HAS_DEFAULT_FACTORY__ else fields

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'isdark',
                'isunion',
                'align',
                'size',
                'fields',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"name={self.name!r}")
            parts.append(f"isdark={self.isdark!r}")
            parts.append(f"isunion={self.isunion!r}")
            parts.append(f"align={self.align!r}")
            parts.append(f"size={self.size!r}")
            if (s := __dc_gen__short_repr__(self.fields)) is not None:
                parts.append(f"fields={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3125a7d8d99aeb4dadd00c555daaf2f7cc67ea88',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('type', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False"
            "), (('bid', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('u_ins', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', 'or_none'), (('u_phi', True, True, N"
            "one, True, False, None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('set_none',)"
            ", (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ir.types', 'Use'),
    ),
)
def _process_dataclass__3125a7d8d99aeb4dadd00c555daaf2f7cc67ea88():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__bid__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__u_ins__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__u_phi__ = __dc_gen__spec__.fields[3].default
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
                    self.bid == other.bid and
                    self.u_ins == other.u_ins and
                    self.u_phi == other.u_phi
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            type=__dc_gen__init__default__type__,
            bid=__dc_gen__init__default__bid__,
            u_ins=__dc_gen__init__default__u_ins__,
            u_phi=__dc_gen__init__default__u_phi__,
        ):
            self.type = type
            self.bid = bid
            self.u_ins = u_ins
            self.u_phi = u_phi

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type',
                'bid',
                'u_ins',
                'u_phi',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"type={self.type!r}")
            parts.append(f"bid={self.bid!r}")
            if (v := self.u_ins) is not None:
                parts.append(f"u_ins={v!r}")
            if (s := __dc_gen__short_repr__(self.u_phi)) is not None:
                parts.append(f"u_phi={s}")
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
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('zext', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('nopw', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('usew', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), "
            "('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.opt.copy', '_Ext'),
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
    installer_sha1='5d1a476ee5216642c2dae1e10d73a6e5306bd480',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('isphi', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e), (('num', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('bid', True"
            ", True, None, True, False, None, False, None), 'instance', 'value', False), (('off', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False), (('ins', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'value', 'or_none'), (('phi_m', True, True, None, True, False, None, False, None)"
            ", 'instance', 'value', 'or_none'), (('phi_p', True, True, None, True, False, None, False, None), 'instance"
            "', 'value', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), ("
            "False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.opt.load', '_Insert'),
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
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('type', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('off', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('blk', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('set"
            "_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.opt.load', '_Loc'),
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
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('ref', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ", (('off', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('sz', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'value', False), (('cls', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, Fal"
            "se), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.opt.load', '_Slice'),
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
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('a', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), "
            "(('b', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False)), False), ((False,)"
            ", (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.opt.mem', '_Range'),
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
            "(((True, True, False, False, False, False, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('t', True, True, None, True, False, None, False, None), 'instance', 'value', False),"
            " (('sz', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('m', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False), (('l', True, True, None, True, False"
            ", None, False, None), 'instance', 'value', False), (('r', True, True, None, True, False, None, False, None"
            "), 'instance', 'factory', False), (('s', True, True, None, True, False, None, False, None), 'instance', 'v"
            "alue', 'short'), (('st', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'"
            ")), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.opt.mem', '_Slot'),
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
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('ip', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False),"
            " (('i', True, True, None, True, False, None, False, None), 'instance', 'value', 'or_none'), (('i1', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', 'or_none')), False), ((False,), (), ('se"
            "t_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.opt.mem', '_Store'),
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
    installer_sha1='01677c0d505477f4819137704018c87dc729b656',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('p', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('vop', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('a0', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('a1', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False), (('v', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), "
            "False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.opt.vect', '_FpSel'),
    ),
)
def _process_dataclass__01677c0d505477f4819137704018c87dc729b656():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__v__ = __dc_gen__spec__.fields[4].default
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
                    self.p == other.p and
                    self.vop == other.vop and
                    self.a0 == other.a0 and
                    self.a1 == other.a1 and
                    self.v == other.v
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            p,
            vop,
            a0,
            a1,
            v=__dc_gen__init__default__v__,
        ):
            self.p = p
            self.vop = vop
            self.a0 = a0
            self.a1 = a1
            self.v = v

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'p',
                'vop',
                'a0',
                'a1',
                'v',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"p={self.p!r}, "
                f"vop={self.vop!r}, "
                f"a0={self.a0!r}, "
                f"a1={self.a1!r}, "
                f"v={self.v!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='195bd737ecb51beebc0ad3ba63edfa21f71b2dae',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('aff', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('step', True"
            ", True, None, True, False, None, False, None), 'instance', 'value', False), (('v', True, True, None, True,"
            " False, None, False, None), 'instance', 'value', False), (('v0', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'value', False), (('vop', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'value', False), (('shift_n', True, True, None, True, False, None, False, None), 'instance', 'value',"
            " False), (('va0', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('va1',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False), (('mem_bytes', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False), (('rep', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'value', False), (('off_c', True, True, None, True, False, None, False"
            ", None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), Fals"
            "e, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.opt.vect', '_Ii'),
    ),
)
def _process_dataclass__195bd737ecb51beebc0ad3ba63edfa21f71b2dae():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__aff__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__kind__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__mem_bytes__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__off_c__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__shift_n__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__step__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__v__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__v0__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__va0__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__va1__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__vop__ = __dc_gen__spec__.fields[5].default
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
                    self.aff == other.aff and
                    self.step == other.step and
                    self.v == other.v and
                    self.v0 == other.v0 and
                    self.vop == other.vop and
                    self.shift_n == other.shift_n and
                    self.va0 == other.va0 and
                    self.va1 == other.va1 and
                    self.mem_bytes == other.mem_bytes and
                    self.rep == other.rep and
                    self.off_c == other.off_c
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            kind=__dc_gen__init__default__kind__,
            aff=__dc_gen__init__default__aff__,
            step=__dc_gen__init__default__step__,
            v=__dc_gen__init__default__v__,
            v0=__dc_gen__init__default__v0__,
            vop=__dc_gen__init__default__vop__,
            shift_n=__dc_gen__init__default__shift_n__,
            va0=__dc_gen__init__default__va0__,
            va1=__dc_gen__init__default__va1__,
            mem_bytes=__dc_gen__init__default__mem_bytes__,
            rep=__dc_gen__init__default__rep__,
            off_c=__dc_gen__init__default__off_c__,
        ):
            self.kind = kind
            self.aff = aff
            self.step = step
            self.v = v
            self.v0 = v0
            self.vop = vop
            self.shift_n = shift_n
            self.va0 = va0
            self.va1 = va1
            self.mem_bytes = mem_bytes
            self.rep = rep
            self.off_c = off_c

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
                'aff',
                'step',
                'v',
                'v0',
                'vop',
                'shift_n',
                'va0',
                'va1',
                'mem_bytes',
                'rep',
                'off_c',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}, "
                f"aff={self.aff!r}, "
                f"step={self.step!r}, "
                f"v={self.v!r}, "
                f"v0={self.v0!r}, "
                f"vop={self.vop!r}, "
                f"shift_n={self.shift_n!r}, "
                f"va0={self.va0!r}, "
                f"va1={self.va1!r}, "
                f"mem_bytes={self.mem_bytes!r}, "
                f"rep={self.rep!r}, "
                f"off_c={self.off_c!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d0182a1898fb08508a159eb0c80bd1448e89c03a',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('p', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('init', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('next_', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'value', False), (('red_ref', True, True, None"
            ", True, False, None, False, None), 'instance', 'value', False), (('red_in_ref', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'value', False), (('isiv', True, True, None, True, False, None, False"
            ", None), 'instance', 'value', False), (('step', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'value', False), (('redop', True, True, None, True, False, None, False, None), 'instance', 'value', F"
            "alse), (('red_ext', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('red"
            "_pre_ext', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('vphi', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('vnext', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False,"
            " False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.opt.vect', '_Pi'),
    ),
)
def _process_dataclass__d0182a1898fb08508a159eb0c80bd1448e89c03a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__init__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__isiv__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__next___ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__red_ext__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__red_in_ref__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__red_pre_ext__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__red_ref__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__redop__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__step__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__vnext__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__vphi__ = __dc_gen__spec__.fields[10].default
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
                    self.p == other.p and
                    self.init == other.init and
                    self.next_ == other.next_ and
                    self.red_ref == other.red_ref and
                    self.red_in_ref == other.red_in_ref and
                    self.isiv == other.isiv and
                    self.step == other.step and
                    self.redop == other.redop and
                    self.red_ext == other.red_ext and
                    self.red_pre_ext == other.red_pre_ext and
                    self.vphi == other.vphi and
                    self.vnext == other.vnext
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            p,
            init=__dc_gen__init__default__init__,
            next_=__dc_gen__init__default__next___,
            red_ref=__dc_gen__init__default__red_ref__,
            red_in_ref=__dc_gen__init__default__red_in_ref__,
            isiv=__dc_gen__init__default__isiv__,
            step=__dc_gen__init__default__step__,
            redop=__dc_gen__init__default__redop__,
            red_ext=__dc_gen__init__default__red_ext__,
            red_pre_ext=__dc_gen__init__default__red_pre_ext__,
            vphi=__dc_gen__init__default__vphi__,
            vnext=__dc_gen__init__default__vnext__,
        ):
            self.p = p
            self.init = init
            self.next_ = next_
            self.red_ref = red_ref
            self.red_in_ref = red_in_ref
            self.isiv = isiv
            self.step = step
            self.redop = redop
            self.red_ext = red_ext
            self.red_pre_ext = red_pre_ext
            self.vphi = vphi
            self.vnext = vnext

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'p',
                'init',
                'next_',
                'red_ref',
                'red_in_ref',
                'isiv',
                'step',
                'redop',
                'red_ext',
                'red_pre_ext',
                'vphi',
                'vnext',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"p={self.p!r}, "
                f"init={self.init!r}, "
                f"next_={self.next_!r}, "
                f"red_ref={self.red_ref!r}, "
                f"red_in_ref={self.red_in_ref!r}, "
                f"isiv={self.isiv!r}, "
                f"step={self.step!r}, "
                f"redop={self.redop!r}, "
                f"red_ext={self.red_ext!r}, "
                f"red_pre_ext={self.red_pre_ext!r}, "
                f"vphi={self.vphi!r}, "
                f"vnext={self.vnext!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='11087008ca5f56c845b6af574136bad15477b6c4',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('src', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False)"
            ", (('dst', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('cls', True,"
            " True, None, True, False, 'i32', False, None), 'instance', 'value', False)), False), ((False,), (), ('set_"
            "none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.regalloc.rega.state', 'Pm'),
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
    installer_sha1='374b96272420d50c26a3dc6943198f7dd500ad4e',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('reg', True, True, None, True, False, None, False, None), 'instance', 'missing', 'shor"
            "t'), (('ts', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('rt', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('w', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', 'short'), (('wmask_lo', True, True, None, True, "
            "False, 'u32', False, None), 'instance', 'value', False), (('wmask_hi', True, True, None, True, False, 'u32"
            "', False, None), 'instance', 'value', False), (('rmask_lo', True, True, None, True, False, 'u32', False, N"
            "one), 'instance', 'value', False), (('rmask_hi', True, True, None, True, False, 'u32', False, None), 'inst"
            "ance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (),"
            " (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.regalloc.rega.state', 'RMap'),
    ),
)
def _process_dataclass__374b96272420d50c26a3dc6943198f7dd500ad4e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__rmask_hi__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__rmask_lo__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__wmask_hi__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__wmask_lo__ = __dc_gen__spec__.fields[4].default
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
            wmask_lo=__dc_gen__init__default__wmask_lo__,
            wmask_hi=__dc_gen__init__default__wmask_hi__,
            rmask_lo=__dc_gen__init__default__rmask_lo__,
            rmask_hi=__dc_gen__init__default__rmask_hi__,
        ):
            self.reg = reg
            self.ts = ts
            self.rt = rt
            self.w = w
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
    installer_sha1='87ac91823a71e1d8491376404cbb6003276d2445',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('off', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False)"
            ", (('n', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('rmask_lo', Tr"
            "ue, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('rmask_hi', True, True, N"
            "one, True, False, 'u32', False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',),"
            " (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.regalloc.rega.state', 'SavedMap'),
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
    installer_sha1='f5fafac418fd66e6d5554f7af3809e20ae6966d8',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('buf', True, True, None, True, False, None, False, None), 'instance', 'missing', 'shor"
            "t'), (('target', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('tm"
            "p', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('mem', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('pm', True, True, None, True,"
            " False, None, False, None), 'instance', 'missing', 'short'), (('m0_ts', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'missing', 'short'), (('m0_rs', True, True, None, True, False, None, False, N"
            "one), 'instance', 'missing', 'short'), (('ra_k', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', 'short'), (('ra_v', True, True, None, True, False, None, False, None), 'instance', 'missi"
            "ng', 'short'), (('prio_keys', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('rl_buf', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (("
            "'snap_ts', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('snap_rs'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('rsave_mask', True"
            ", True, None, True, False, False, False, None), 'instance', 'value', False), (('gpr_mask', True, True, Non"
            "e, True, False, False, False, None), 'instance', 'value', False), (('fpr_mask', True, True, None, True, Fa"
            "lse, False, False, None), 'instance', 'value', False), (('regu_lo', True, True, None, True, False, 'u32', "
            "False, None), 'instance', 'value', False), (('regu_hi', True, True, None, True, False, 'u32', False, None)"
            ", 'instance', 'value', False), (('npm', True, True, None, True, False, 'i32', False, None), 'instance', 'v"
            "alue', False), (('pm_slot', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False"
            "), (('pm_slot_tid', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('pm"
            "_vslot', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('snap_pos', Tr"
            "ue, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('loop', True, True, None,"
            " True, False, 'i32', False, None), 'instance', 'value', False), (('stmov', True, True, None, True, False, "
            "'i32', False, None), 'instance', 'value', False), (('stblk', True, True, None, True, False, 'i32', False, "
            "None), 'instance', 'value', False), (('gpr0', True, True, None, True, False, 'i32', False, None), 'instanc"
            "e', 'value', False), (('gpr1', True, True, None, True, False, 'i32', False, None), 'instance', 'value', Fa"
            "lse), (('fpr0', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('fpr1',"
            " True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('nreg', True, True, No"
            "ne, True, False, 'i32', False, None), 'instance', 'value', False), (('gpr_lo', True, True, None, True, Fal"
            "se, 'u32', False, None), 'instance', 'value', False), (('gpr_hi', True, True, None, True, False, 'u32', Fa"
            "lse, None), 'instance', 'value', False), (('fpr_lo', True, True, None, True, False, 'u32', False, None), '"
            "instance', 'value', False), (('fpr_hi', True, True, None, True, False, 'u32', False, None), 'instance', 'v"
            "alue', False), (('two_addr', True, True, None, True, False, 'bool', False, None), 'instance', 'value', Fal"
            "se), (('fn', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('dumper',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('check_abort', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('set_"
            "none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.regalloc.rega.state', '_Rega'),
    ),
)
def _process_dataclass__f5fafac418fd66e6d5554f7af3809e20ae6966d8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__check_abort__ = __dc_gen__spec__.fields[38].default
        __dc_gen__init__default__dumper__ = __dc_gen__spec__.fields[37].default
        __dc_gen__init__default__fn__ = __dc_gen__spec__.fields[36].default
        __dc_gen__init__default__fpr0__ = __dc_gen__spec__.fields[28].default
        __dc_gen__init__default__fpr1__ = __dc_gen__spec__.fields[29].default
        __dc_gen__init__default__fpr_hi__ = __dc_gen__spec__.fields[34].default
        __dc_gen__init__default__fpr_lo__ = __dc_gen__spec__.fields[33].default
        __dc_gen__init__default__fpr_mask__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__gpr0__ = __dc_gen__spec__.fields[26].default
        __dc_gen__init__default__gpr1__ = __dc_gen__spec__.fields[27].default
        __dc_gen__init__default__gpr_hi__ = __dc_gen__spec__.fields[32].default
        __dc_gen__init__default__gpr_lo__ = __dc_gen__spec__.fields[31].default
        __dc_gen__init__default__gpr_mask__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__loop__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__default__npm__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__nreg__ = __dc_gen__spec__.fields[30].default
        __dc_gen__init__default__pm_slot__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__pm_slot_tid__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__pm_vslot__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__regu_hi__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__regu_lo__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rsave_mask__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__snap_pos__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__stblk__ = __dc_gen__spec__.fields[25].default
        __dc_gen__init__default__stmov__ = __dc_gen__spec__.fields[24].default
        __dc_gen__init__default__two_addr__ = __dc_gen__spec__.fields[35].default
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
                    self.buf == other.buf and
                    self.target == other.target and
                    self.tmp == other.tmp and
                    self.mem == other.mem and
                    self.pm == other.pm and
                    self.m0_ts == other.m0_ts and
                    self.m0_rs == other.m0_rs and
                    self.ra_k == other.ra_k and
                    self.ra_v == other.ra_v and
                    self.prio_keys == other.prio_keys and
                    self.rl_buf == other.rl_buf and
                    self.snap_ts == other.snap_ts and
                    self.snap_rs == other.snap_rs and
                    self.rsave_mask == other.rsave_mask and
                    self.gpr_mask == other.gpr_mask and
                    self.fpr_mask == other.fpr_mask and
                    self.regu_lo == other.regu_lo and
                    self.regu_hi == other.regu_hi and
                    self.npm == other.npm and
                    self.pm_slot == other.pm_slot and
                    self.pm_slot_tid == other.pm_slot_tid and
                    self.pm_vslot == other.pm_vslot and
                    self.snap_pos == other.snap_pos and
                    self.loop == other.loop and
                    self.stmov == other.stmov and
                    self.stblk == other.stblk and
                    self.gpr0 == other.gpr0 and
                    self.gpr1 == other.gpr1 and
                    self.fpr0 == other.fpr0 and
                    self.fpr1 == other.fpr1 and
                    self.nreg == other.nreg and
                    self.gpr_lo == other.gpr_lo and
                    self.gpr_hi == other.gpr_hi and
                    self.fpr_lo == other.fpr_lo and
                    self.fpr_hi == other.fpr_hi and
                    self.two_addr == other.two_addr and
                    self.fn == other.fn and
                    self.dumper == other.dumper and
                    self.check_abort == other.check_abort
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            buf,
            target,
            tmp,
            mem,
            pm,
            m0_ts,
            m0_rs,
            ra_k,
            ra_v,
            prio_keys,
            rl_buf,
            snap_ts,
            snap_rs,
            rsave_mask=__dc_gen__init__default__rsave_mask__,
            gpr_mask=__dc_gen__init__default__gpr_mask__,
            fpr_mask=__dc_gen__init__default__fpr_mask__,
            regu_lo=__dc_gen__init__default__regu_lo__,
            regu_hi=__dc_gen__init__default__regu_hi__,
            npm=__dc_gen__init__default__npm__,
            pm_slot=__dc_gen__init__default__pm_slot__,
            pm_slot_tid=__dc_gen__init__default__pm_slot_tid__,
            pm_vslot=__dc_gen__init__default__pm_vslot__,
            snap_pos=__dc_gen__init__default__snap_pos__,
            loop=__dc_gen__init__default__loop__,
            stmov=__dc_gen__init__default__stmov__,
            stblk=__dc_gen__init__default__stblk__,
            gpr0=__dc_gen__init__default__gpr0__,
            gpr1=__dc_gen__init__default__gpr1__,
            fpr0=__dc_gen__init__default__fpr0__,
            fpr1=__dc_gen__init__default__fpr1__,
            nreg=__dc_gen__init__default__nreg__,
            gpr_lo=__dc_gen__init__default__gpr_lo__,
            gpr_hi=__dc_gen__init__default__gpr_hi__,
            fpr_lo=__dc_gen__init__default__fpr_lo__,
            fpr_hi=__dc_gen__init__default__fpr_hi__,
            two_addr=__dc_gen__init__default__two_addr__,
            fn=__dc_gen__init__default__fn__,
            dumper=__dc_gen__init__default__dumper__,
            check_abort=__dc_gen__init__default__check_abort__,
        ):
            self.buf = buf
            self.target = target
            self.tmp = tmp
            self.mem = mem
            self.pm = pm
            self.m0_ts = m0_ts
            self.m0_rs = m0_rs
            self.ra_k = ra_k
            self.ra_v = ra_v
            self.prio_keys = prio_keys
            self.rl_buf = rl_buf
            self.snap_ts = snap_ts
            self.snap_rs = snap_rs
            self.rsave_mask = rsave_mask
            self.gpr_mask = gpr_mask
            self.fpr_mask = fpr_mask
            self.regu_lo = regu_lo
            self.regu_hi = regu_hi
            self.npm = npm
            self.pm_slot = pm_slot
            self.pm_slot_tid = pm_slot_tid
            self.pm_vslot = pm_vslot
            self.snap_pos = snap_pos
            self.loop = loop
            self.stmov = stmov
            self.stblk = stblk
            self.gpr0 = gpr0
            self.gpr1 = gpr1
            self.fpr0 = fpr0
            self.fpr1 = fpr1
            self.nreg = nreg
            self.gpr_lo = gpr_lo
            self.gpr_hi = gpr_hi
            self.fpr_lo = fpr_lo
            self.fpr_hi = fpr_hi
            self.two_addr = two_addr
            self.fn = fn
            self.dumper = dumper
            self.check_abort = check_abort

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'buf',
                'target',
                'tmp',
                'mem',
                'pm',
                'm0_ts',
                'm0_rs',
                'ra_k',
                'ra_v',
                'prio_keys',
                'rl_buf',
                'snap_ts',
                'snap_rs',
                'rsave_mask',
                'gpr_mask',
                'fpr_mask',
                'regu_lo',
                'regu_hi',
                'npm',
                'pm_slot',
                'pm_slot_tid',
                'pm_vslot',
                'snap_pos',
                'loop',
                'stmov',
                'stblk',
                'gpr0',
                'gpr1',
                'fpr0',
                'fpr1',
                'nreg',
                'gpr_lo',
                'gpr_hi',
                'fpr_lo',
                'fpr_hi',
                'two_addr',
                'fn',
                'dumper',
                'check_abort',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.buf)) is not None:
                parts.append(f"buf={s}")
            if (s := __dc_gen__short_repr__(self.target)) is not None:
                parts.append(f"target={s}")
            if (s := __dc_gen__short_repr__(self.tmp)) is not None:
                parts.append(f"tmp={s}")
            if (s := __dc_gen__short_repr__(self.mem)) is not None:
                parts.append(f"mem={s}")
            if (s := __dc_gen__short_repr__(self.pm)) is not None:
                parts.append(f"pm={s}")
            if (s := __dc_gen__short_repr__(self.m0_ts)) is not None:
                parts.append(f"m0_ts={s}")
            if (s := __dc_gen__short_repr__(self.m0_rs)) is not None:
                parts.append(f"m0_rs={s}")
            if (s := __dc_gen__short_repr__(self.ra_k)) is not None:
                parts.append(f"ra_k={s}")
            if (s := __dc_gen__short_repr__(self.ra_v)) is not None:
                parts.append(f"ra_v={s}")
            if (s := __dc_gen__short_repr__(self.prio_keys)) is not None:
                parts.append(f"prio_keys={s}")
            if (s := __dc_gen__short_repr__(self.rl_buf)) is not None:
                parts.append(f"rl_buf={s}")
            if (s := __dc_gen__short_repr__(self.snap_ts)) is not None:
                parts.append(f"snap_ts={s}")
            if (s := __dc_gen__short_repr__(self.snap_rs)) is not None:
                parts.append(f"snap_rs={s}")
            parts.append(f"rsave_mask={self.rsave_mask!r}")
            parts.append(f"gpr_mask={self.gpr_mask!r}")
            parts.append(f"fpr_mask={self.fpr_mask!r}")
            parts.append(f"regu_lo={self.regu_lo!r}")
            parts.append(f"regu_hi={self.regu_hi!r}")
            parts.append(f"npm={self.npm!r}")
            parts.append(f"pm_slot={self.pm_slot!r}")
            parts.append(f"pm_slot_tid={self.pm_slot_tid!r}")
            parts.append(f"pm_vslot={self.pm_vslot!r}")
            parts.append(f"snap_pos={self.snap_pos!r}")
            parts.append(f"loop={self.loop!r}")
            parts.append(f"stmov={self.stmov!r}")
            parts.append(f"stblk={self.stblk!r}")
            parts.append(f"gpr0={self.gpr0!r}")
            parts.append(f"gpr1={self.gpr1!r}")
            parts.append(f"fpr0={self.fpr0!r}")
            parts.append(f"fpr1={self.fpr1!r}")
            parts.append(f"nreg={self.nreg!r}")
            parts.append(f"gpr_lo={self.gpr_lo!r}")
            parts.append(f"gpr_hi={self.gpr_hi!r}")
            parts.append(f"fpr_lo={self.fpr_lo!r}")
            parts.append(f"fpr_hi={self.fpr_hi!r}")
            parts.append(f"two_addr={self.two_addr!r}")
            if (s := __dc_gen__short_repr__(self.fn)) is not None:
                parts.append(f"fn={s}")
            if (s := __dc_gen__short_repr__(self.dumper)) is not None:
                parts.append(f"dumper={s}")
            if (s := __dc_gen__short_repr__(self.check_abort)) is not None:
                parts.append(f"check_abort={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8dcc35cad17e0e33e6b8aeb405b6bb5a200d9f0e',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, False, False, False, False"
            ", False, False), ((('first_slot', True, True, None, True, False, 'i32', False, None), 'instance', 'value',"
            " False), (('fn_slot', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('"
            "vwidth', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('nw', True, Tr"
            "ue, None, True, False, 'i32', False, None), 'instance', 'value', False), (('ew', True, True, None, True, F"
            "alse, 'i32', False, None), 'instance', 'value', False), (('tail_mask1', True, True, None, True, False, 'i6"
            "4', False, None), 'instance', 'value', False), (('tail_mask2', True, True, None, True, False, 'i64', False"
            ", None), 'instance', 'value', False), (('tail_mask4', True, True, None, True, False, 'i64', False, None), "
            "'instance', 'value', False), (('tail_mask8', True, True, None, True, False, 'i64', False, None), 'instance"
            "', 'value', False), (('cold_sites', True, True, None, True, False, None, False, None), 'instance', 'factor"
            "y', 'short'), (('mem', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'),"
            " (('idx_arr', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('width"
            "s_arr', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('used_arr', "
            "True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('use_w', True, True,"
            " None, True, False, None, False, None), 'instance', 'factory', 'short'), (('kill_w', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'factory', 'short'), (('interf_w', True, True, None, True, False"
            ", None, False, None), 'instance', 'factory', 'short'), (('live_w', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'factory', 'short'), (('slot_wi', True, True, None, True, False, None, False, None"
            "), 'instance', 'factory', 'short'), (('slot_bit', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'factory', 'short'), (('all_ops', True, True, None, True, False, None, False, None), 'instance', 'f"
            "actory', 'short'), (('blk_jmp', True, True, None, True, False, None, False, None), 'instance', 'factory', "
            "'short'), (('colored_w', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'"
            "), (('placed_pos', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('"
            "busy_w', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('pos_wi', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('pos_bit1', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('pos_bit2', True, True, None,"
            " True, False, None, False, None), 'instance', 'factory', 'short'), (('pos_bit4', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'factory', 'short'), (('pos_bit8', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'factory', 'short'), (('loc_arr', True, True, None, True, False, None, False"
            ", None), 'instance', 'factory', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), "
            "False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.regalloc.stack.wide', '_WideState'),
    ),
)
def _process_dataclass__8dcc35cad17e0e33e6b8aeb405b6bb5a200d9f0e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__ew__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__first_slot__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__fn_slot__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__nw__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__tail_mask1__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__tail_mask2__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__tail_mask4__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__tail_mask8__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__vwidth__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__factory__all_ops__ = __dc_gen__spec__.fields[20].default_factory
        __dc_gen__init__factory__blk_jmp__ = __dc_gen__spec__.fields[21].default_factory
        __dc_gen__init__factory__busy_w__ = __dc_gen__spec__.fields[24].default_factory
        __dc_gen__init__factory__cold_sites__ = __dc_gen__spec__.fields[9].default_factory
        __dc_gen__init__factory__colored_w__ = __dc_gen__spec__.fields[22].default_factory
        __dc_gen__init__factory__idx_arr__ = __dc_gen__spec__.fields[11].default_factory
        __dc_gen__init__factory__interf_w__ = __dc_gen__spec__.fields[16].default_factory
        __dc_gen__init__factory__kill_w__ = __dc_gen__spec__.fields[15].default_factory
        __dc_gen__init__factory__live_w__ = __dc_gen__spec__.fields[17].default_factory
        __dc_gen__init__factory__loc_arr__ = __dc_gen__spec__.fields[30].default_factory
        __dc_gen__init__factory__mem__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory__placed_pos__ = __dc_gen__spec__.fields[23].default_factory
        __dc_gen__init__factory__pos_bit1__ = __dc_gen__spec__.fields[26].default_factory
        __dc_gen__init__factory__pos_bit2__ = __dc_gen__spec__.fields[27].default_factory
        __dc_gen__init__factory__pos_bit4__ = __dc_gen__spec__.fields[28].default_factory
        __dc_gen__init__factory__pos_bit8__ = __dc_gen__spec__.fields[29].default_factory
        __dc_gen__init__factory__pos_wi__ = __dc_gen__spec__.fields[25].default_factory
        __dc_gen__init__factory__slot_bit__ = __dc_gen__spec__.fields[19].default_factory
        __dc_gen__init__factory__slot_wi__ = __dc_gen__spec__.fields[18].default_factory
        __dc_gen__init__factory__use_w__ = __dc_gen__spec__.fields[14].default_factory
        __dc_gen__init__factory__used_arr__ = __dc_gen__spec__.fields[13].default_factory
        __dc_gen__init__factory__widths_arr__ = __dc_gen__spec__.fields[12].default_factory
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
                    self.vwidth == other.vwidth and
                    self.nw == other.nw and
                    self.ew == other.ew and
                    self.tail_mask1 == other.tail_mask1 and
                    self.tail_mask2 == other.tail_mask2 and
                    self.tail_mask4 == other.tail_mask4 and
                    self.tail_mask8 == other.tail_mask8 and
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
                    self.pos_bit4 == other.pos_bit4 and
                    self.pos_bit8 == other.pos_bit8 and
                    self.loc_arr == other.loc_arr
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            first_slot=__dc_gen__init__default__first_slot__,
            fn_slot=__dc_gen__init__default__fn_slot__,
            vwidth=__dc_gen__init__default__vwidth__,
            nw=__dc_gen__init__default__nw__,
            ew=__dc_gen__init__default__ew__,
            tail_mask1=__dc_gen__init__default__tail_mask1__,
            tail_mask2=__dc_gen__init__default__tail_mask2__,
            tail_mask4=__dc_gen__init__default__tail_mask4__,
            tail_mask8=__dc_gen__init__default__tail_mask8__,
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
            pos_bit4=__dc_gen__HAS_DEFAULT_FACTORY__,
            pos_bit8=__dc_gen__HAS_DEFAULT_FACTORY__,
            loc_arr=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.first_slot = first_slot
            self.fn_slot = fn_slot
            self.vwidth = vwidth
            self.nw = nw
            self.ew = ew
            self.tail_mask1 = tail_mask1
            self.tail_mask2 = tail_mask2
            self.tail_mask4 = tail_mask4
            self.tail_mask8 = tail_mask8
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
            self.pos_bit4 = __dc_gen__init__factory__pos_bit4__() if pos_bit4 is __dc_gen__HAS_DEFAULT_FACTORY__ else pos_bit4
            self.pos_bit8 = __dc_gen__init__factory__pos_bit8__() if pos_bit8 is __dc_gen__HAS_DEFAULT_FACTORY__ else pos_bit8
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
                'vwidth',
                'nw',
                'ew',
                'tail_mask1',
                'tail_mask2',
                'tail_mask4',
                'tail_mask8',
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
                'pos_bit4',
                'pos_bit8',
                'loc_arr',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"first_slot={self.first_slot!r}")
            parts.append(f"fn_slot={self.fn_slot!r}")
            parts.append(f"vwidth={self.vwidth!r}")
            parts.append(f"nw={self.nw!r}")
            parts.append(f"ew={self.ew!r}")
            parts.append(f"tail_mask1={self.tail_mask1!r}")
            parts.append(f"tail_mask2={self.tail_mask2!r}")
            parts.append(f"tail_mask4={self.tail_mask4!r}")
            parts.append(f"tail_mask8={self.tail_mask8!r}")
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
            if (s := __dc_gen__short_repr__(self.pos_bit4)) is not None:
                parts.append(f"pos_bit4={s}")
            if (s := __dc_gen__short_repr__(self.pos_bit8)) is not None:
                parts.append(f"pos_bit8={s}")
            if (s := __dc_gen__short_repr__(self.loc_arr)) is not None:
                parts.append(f"loc_arr={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
