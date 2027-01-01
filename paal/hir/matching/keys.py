"""
Pre-compile SHA-256 structural cache keys for HIR `RuleSet`s (Strategy 2 in `paal.utils.pygen.keys`).

Computes a deterministic digest directly from the `RuleSet` AST BEFORE decision-tree compilation (`compile_ruleset`) or
source generation (`generate_source`) runs, so pregen cache hits skip all compilation work completely.
"""
import enum
import typing as ta

from ...utils.cached import cached_nullary
from ...utils.pygen import UncacheableKeyError
from ...utils.pygen import implementation_key as pygen_implementation_key
from ...utils.pygen import import_info
from ...utils.pygen import literal_key
from ...utils.pygen import schema_stamp
from ...utils.pygen import sha256_key
from .patterns import AndPat
from .patterns import AnyPat
from .patterns import AttrPat
from .patterns import ConstPat
from .patterns import Extractor
from .patterns import ExtractPat
from .patterns import InPat
from .patterns import NotNonePat
from .patterns import NotPat
from .patterns import OpPat
from .patterns import OrPat
from .patterns import Pat
from .patterns import PredPat
from .patterns import TraitPat
from .patterns import TypePat
from .patterns import Var
from .rules import Rule
from .rules import RuleSet


##


MATCHER_FORMAT_VERSION = 3


@cached_nullary
def matcher_implementation_key() -> str:
    """Digest of matcher rule/pattern schemas and pregen format version."""

    return pygen_implementation_key(
        'hir.matching',
        MATCHER_FORMAT_VERSION,
        schema_stamp(Rule),
        schema_stamp(RuleSet),
        schema_stamp(Var),
        schema_stamp(Extractor),
        schema_stamp(AnyPat),
        schema_stamp(TypePat),
        schema_stamp(ConstPat),
        schema_stamp(InPat),
        schema_stamp(OpPat),
        schema_stamp(AttrPat),
        schema_stamp(AndPat),
        schema_stamp(NotPat),
        schema_stamp(NotNonePat),
        schema_stamp(TraitPat),
        schema_stamp(ExtractPat),
        schema_stamp(OrPat),
        schema_stamp(PredPat),
    )


def _key_ref(obj: ta.Any) -> tuple[str, ...]:
    mod, qn = import_info(obj)
    if mod is None or qn is None or '<locals>' in qn:
        raise UncacheableKeyError(f'Non-importable matcher object: {obj!r}')
    return ('ref', mod, qn)


def _key_value(val: ta.Any) -> ta.Any:
    if val is None or isinstance(val, (bool, int, str, bytes, float)):
        return ('lit', type(val).__name__, literal_key(val))
    if isinstance(val, enum.Enum):
        if val.name and val.name.isidentifier():
            return _key_ref(val)
        return ('flag', _key_ref(type(val)), literal_key(val.value))
    if isinstance(val, type):
        return _key_ref(val)
    if isinstance(val, tuple):
        return ('tuple', tuple(_key_value(v) for v in val))
    if isinstance(val, frozenset):
        return ('frozenset', tuple(sorted((_key_value(v) for v in val), key=repr)))
    return _key_ref(val)


def _key_var(
        v: Var[ta.Any] | None,
        var_ids: dict[int, int],
) -> tuple[ta.Any, ...] | None:
    if v is None:
        return None
    vid = var_ids.get(id(v))
    if vid is None:
        vid = len(var_ids)
        var_ids[id(v)] = vid

    typ_k: ta.Any
    if v.typ is None:
        typ_k = None
    elif isinstance(v.typ, tuple):
        typ_k = tuple(_key_ref(t) for t in v.typ)
    else:
        typ_k = _key_ref(v.typ)
    return (vid, v.name, typ_k)


def _key_extractor(ext: Extractor[ta.Any, ta.Any]) -> tuple[ta.Any, ...]:
    return (
        ext.name,
        _key_ref(ext.fn),
        ext.fallible,
        ext.pure,
        _key_ref(ext.identity_unless_type) if ext.identity_unless_type is not None else None,
    )


def _key_pat(pat: Pat, var_ids: dict[int, int]) -> tuple[ta.Any, ...]:
    if isinstance(pat, AnyPat):
        return ('Any', _key_var(pat.bind, var_ids))
    if isinstance(pat, TypePat):
        return ('Type', tuple(_key_ref(t) for t in pat.types), pat.exact, _key_var(pat.bind, var_ids))
    if isinstance(pat, ConstPat):
        return ('Const', _key_value(pat.value), pat.by_identity, _key_var(pat.bind, var_ids))
    if isinstance(pat, InPat):
        return ('In', tuple(_key_value(v) for v in pat.values), _key_var(pat.bind, var_ids))
    if isinstance(pat, NotNonePat):
        return ('NotNone', _key_var(pat.bind, var_ids))
    if isinstance(pat, TraitPat):
        return ('Trait', _key_value(pat.trait), _key_var(pat.bind, var_ids))
    if isinstance(pat, AttrPat):
        return ('Attr', pat.attr, _key_pat(pat.inner, var_ids), _key_var(pat.bind, var_ids))
    if isinstance(pat, AndPat):
        return ('And', tuple(_key_pat(p, var_ids) for p in pat.pats), _key_var(pat.bind, var_ids))
    if isinstance(pat, NotPat):
        return ('Not', _key_pat(pat.inner, var_ids), _key_var(pat.bind, var_ids))
    if isinstance(pat, OpPat):
        return (
            'Op',
            tuple(_key_ref(t) for t in pat.types),
            tuple(_key_pat(a, var_ids) for a in pat.args) if pat.args is not None else None,
            tuple((k, _key_pat(v, var_ids)) for k, v in pat.attrs),
            pat.exact_args,
            pat.commutative,
            pat.exact_type,
            _key_var(pat.bind, var_ids),
            _key_ref(pat.pred) if pat.pred is not None else None,
        )
    if isinstance(pat, ExtractPat):
        return (
            'Extract',
            _key_extractor(pat.extractor),
            _key_pat(pat.inner, var_ids),
            _key_var(pat.bind_raw, var_ids),
        )
    if isinstance(pat, OrPat):
        return (
            'Or',
            tuple(_key_pat(a, var_ids) for a in pat.alts),
            _key_var(pat.bind, var_ids),
        )
    if isinstance(pat, PredPat):
        return (
            'Pred',
            _key_ref(pat.fn),
            _key_pat(pat.inner, var_ids),
            pat.name,
            _key_var(pat.bind, var_ids),
        )
    raise TypeError(pat)


def _key_rule(rule: Rule[ta.Any, ta.Any]) -> tuple[ta.Any, ...]:
    var_ids: dict[int, int] = {}
    return (
        rule.name,
        _key_pat(rule.pattern, var_ids),
        _key_ref(rule.handler),
        rule.call_mode,
        tuple(_key_var(v, var_ids) for v in rule.param_vars),
        rule.pass_ctx,
        rule.priority,
        rule.group,
        rule.infallible,
    )


def ruleset_key(
        ruleset: RuleSet[ta.Any, ta.Any],
        *,
        trace: bool = False,
) -> str:
    """
    Compute a deterministic SHA-256 structural key directly from `ruleset`.

    Raises `UncacheableKeyError` if any handler, type, extractor, predicate, or value is not top-level importable.
    """

    payload = (
        matcher_implementation_key(),
        ruleset.name,
        ruleset.dispatch_by,
        trace,
        tuple(_key_rule(r) for r in ruleset.rules),
    )
    return sha256_key(payload)
