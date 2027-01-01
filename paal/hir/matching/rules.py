"""
Layer 2C annotation-driven rules, Layer 2B registration, and immutable composable `RuleSet`.

Completely injector-oblivious: rule sets are pure immutable values passed via constructors and composed with
`RuleSet.of(...)` or `rs1 + rs2`. Zero source-file reading and zero AST parsing; Layer 2C inspects runtime type
annotations via `typing.get_type_hints(..., include_extras=True)` and `inspect.signature`.
"""
import annotationlib
import inspect
import types
import typing as ta

from ...utils import check
from ...utils import dataclasses as dc
from .patterns import AndPat
from .patterns import AnyPat
from .patterns import AttrEq
from .patterns import AttrIn
from .patterns import AttrIs
from .patterns import AttrIsNot
from .patterns import AttrNotEq
from .patterns import AttrNotIn
from .patterns import AttrPat
from .patterns import ConstOf
from .patterns import ConstPat
from .patterns import Extractor
from .patterns import ExtractPat
from .patterns import HasTrait
from .patterns import InPat
from .patterns import IsNoneMarker
from .patterns import IsNotNoneMarker
from .patterns import Match
from .patterns import NotNonePat
from .patterns import NotPat
from .patterns import ObjIs
from .patterns import OpPat
from .patterns import OrPat
from .patterns import Pat
from .patterns import Pred
from .patterns import PredPat
from .patterns import RepIs
from .patterns import TraitPat
from .patterns import TypePat
from .patterns import ValEq
from .patterns import ValIn
from .patterns import Var
from .patterns import _is_leaf_type
from .patterns import _is_wildcard_base
from .patterns import _literal_by_identity
from .patterns import collect_all_pat_vars
from .patterns import collect_pat_vars
from .patterns import op_pat
from .patterns import to_pat


CtxT = ta.TypeVar('CtxT')
ResT = ta.TypeVar('ResT')
FnT = ta.TypeVar('FnT', bound=ta.Callable[..., ta.Any])

CallMode: ta.TypeAlias = ta.Literal['direct', 'match']
DispatchBy: ta.TypeAlias = ta.Literal['type', 'value'] | tuple[str, ...]


def normalize_dispatch_by(dispatch_by: str | tuple[str, ...]) -> DispatchBy:
    """Normalize a root dispatch specification into `'type'`, `'value'`, or a non-empty attribute-name tuple."""

    if dispatch_by == 'type':
        return 'type'
    if dispatch_by == 'value':
        return 'value'
    if isinstance(dispatch_by, str):
        check.arg(dispatch_by.isidentifier(), f'dispatch_by attribute must be an identifier, got {dispatch_by!r}')
        return (dispatch_by,)
    if isinstance(dispatch_by, tuple):
        check.arg(len(dispatch_by) > 0, 'dispatch_by attribute path must be non-empty')
        for step in dispatch_by:
            check.arg(
                isinstance(step, str) and step.isidentifier(),
                f'dispatch_by attribute step must be an identifier, got {step!r}',
            )
        return dispatch_by
    raise TypeError(f'Unsupported dispatch_by specification: {dispatch_by!r}')


##


@dc.dataclass(frozen=True, slots=True)
class Rule(ta.Generic[CtxT, ResT]):
    """A single declarative rewrite/dispatch rule compiled by the decision-tree compiler."""

    name: str
    pattern: Pat
    handler: ta.Callable[..., ta.Any]
    call_mode: CallMode
    param_vars: tuple[Var[ta.Any], ...]
    pass_ctx: bool = True
    priority: int = 0
    group: str = ''
    infallible: bool = False


@dc.dataclass(frozen=True, slots=True)
class RuleSet(ta.Generic[CtxT, ResT]):
    """Immutable, composable collection of typed `Rule`s."""

    rules: tuple[Rule[CtxT, ResT], ...] = dc.field(default=()) | dc.field_options(repr_fn='short')
    name: str = ''
    dispatch_by: DispatchBy = 'type'

    @classmethod
    def empty(
            cls,
            name: str = '',
            *,
            dispatch_by: str | tuple[str, ...] = 'type',
    ) -> RuleSet[CtxT, ResT]:
        return cls(rules=(), name=name, dispatch_by=normalize_dispatch_by(dispatch_by))

    @classmethod
    def of(
            cls,
            *items: Rule[CtxT, ResT] | RuleSet[CtxT, ResT],
            name: str = '',
            dispatch_by: str | tuple[str, ...] | None = None,
    ) -> RuleSet[CtxT, ResT]:
        flat: list[Rule[CtxT, ResT]] = []
        resolved_db: DispatchBy | None = normalize_dispatch_by(dispatch_by) if dispatch_by is not None else None
        for item in items:
            if isinstance(item, RuleSet):
                if resolved_db is None:
                    resolved_db = item.dispatch_by
                elif item.dispatch_by != resolved_db:
                    raise ValueError(
                        f'Cannot combine RuleSets with mismatched dispatch_by: '
                        f'{resolved_db!r} vs {item.dispatch_by!r}',
                    )
                flat.extend(item.rules)
            else:
                flat.append(item)
        return cls(rules=tuple(flat), name=name, dispatch_by=resolved_db or 'type')

    def __len__(self) -> int:
        return len(self.rules)

    def __iter__(self) -> ta.Iterator[Rule[CtxT, ResT]]:
        return iter(self.rules)

    def __add__(self, other: RuleSet[CtxT, ResT]) -> RuleSet[CtxT, ResT]:
        if not isinstance(other, RuleSet):
            return NotImplemented
        if self.dispatch_by != other.dispatch_by:
            raise ValueError(
                f'Cannot combine RuleSets with mismatched dispatch_by: '
                f'{self.dispatch_by!r} vs {other.dispatch_by!r}',
            )
        combined_name = f'{self.name}+{other.name}' if (self.name and other.name) else (self.name or other.name)
        return RuleSet(rules=(*self.rules, *other.rules), name=combined_name, dispatch_by=self.dispatch_by)

    def with_rule(self, rule: Rule[CtxT, ResT]) -> RuleSet[CtxT, ResT]:
        return RuleSet(rules=(*self.rules, rule), name=self.name, dispatch_by=self.dispatch_by)

    def without_group(self, group: str) -> RuleSet[CtxT, ResT]:
        return RuleSet(
            rules=tuple(r for r in self.rules if r.group != group),
            name=self.name,
            dispatch_by=self.dispatch_by,
        )

    def without_name(self, name: str) -> RuleSet[CtxT, ResT]:
        return RuleSet(
            rules=tuple(r for r in self.rules if r.name != name),
            name=self.name,
            dispatch_by=self.dispatch_by,
        )

    def filter(self, pred: ta.Callable[[Rule[CtxT, ResT]], bool]) -> RuleSet[CtxT, ResT]:
        return RuleSet(
            rules=tuple(r for r in self.rules if pred(r)),
            name=self.name,
            dispatch_by=self.dispatch_by,
        )

    def ordered_rules(self) -> tuple[Rule[CtxT, ResT], ...]:
        """Rules sorted deterministically by descending `priority`, preserving registration order on ties."""

        return tuple(
            r for _, r in sorted(
                enumerate(self.rules),
                key=lambda pair: (-pair[1].priority, pair[0]),
            )
        )


# Annotation parsing helpers for Layer 2C


def _unwrap_annotated(hint: ta.Any) -> tuple[ta.Any, tuple[ta.Any, ...]]:
    if ta.get_origin(hint) is ta.Annotated:
        args = ta.get_args(hint)
        return args[0], args[1:]
    return hint, ()


def _extract_class_tuple(base: ta.Any) -> tuple[type, ...] | None:
    if base is ta.Any or base is object:
        return None
    if isinstance(base, type):
        return (base,)
    origin = ta.get_origin(base)
    if origin is types.UnionType or origin is ta.Union:
        parts = ta.get_args(base)
        classes: list[type] = []
        for p in parts:
            if not isinstance(p, type):
                raise TypeError(f'Pattern annotation union member must be a concrete class, got {p!r}')
            classes.append(p)
        return tuple(classes)
    if origin is not None and isinstance(origin, type):
        return (origin,)
    raise TypeError(f'Unsupported pattern annotation: {base!r}')


def _apply_markers(
        base_types: tuple[type, ...] | None,
        markers: tuple[ta.Any, ...],
        bind: Var[ta.Any] | None,
        *,
        extra_attrs: ta.Mapping[str, ta.Any] | None = None,
        args_pats: tuple[Pat, ...] | None = None,
        exact_args: bool = True,
        commutative: bool = False,
        extra_pred: ta.Callable[[ta.Any], bool] | None = None,
        check_base_type: bool = True,
) -> Pat:
    extractors: list[Extractor[ta.Any, ta.Any]] = []
    attr_map: dict[str, Pat] = {}
    preds: list[Pred] = []
    extra_pats: list[Pat] = []

    def _put_attr(k: str, p: Pat) -> None:
        if k in attr_map:
            attr_map[k] = attr_map[k] & p
        else:
            attr_map[k] = p

    if extra_attrs:
        for k, v in extra_attrs.items():
            _put_attr(k, v if isinstance(v, Pat) else ConstPat(value=v, by_identity=_literal_by_identity(v)))

    for m in markers:
        if isinstance(m, Extractor):
            extractors.append(m)
        elif isinstance(m, ValEq):
            _put_attr('value', ConstPat(value=m.value, by_identity=_literal_by_identity(m.value)))
        elif isinstance(m, ValIn):
            _put_attr('value', InPat(values=m.values))
        elif isinstance(m, ObjIs):
            _put_attr('obj', ConstPat(value=m.value, by_identity=True))
        elif isinstance(m, ConstOf):
            _put_attr('obj', TypePat(types=m.types, exact=True))
        elif isinstance(m, RepIs):
            _put_attr('rep', ConstPat(value=m.rep, by_identity=True))
        elif isinstance(m, AttrEq):
            _put_attr(m.attr, ConstPat(value=m.value, by_identity=False))
        elif isinstance(m, AttrIs):
            _put_attr(m.attr, ConstPat(value=m.value, by_identity=True))
        elif isinstance(m, AttrIn):
            _put_attr(m.attr, InPat(values=m.values))
        elif isinstance(m, AttrNotEq):
            _put_attr(m.attr, NotPat(inner=ConstPat(value=m.value, by_identity=False)))
        elif isinstance(m, AttrIsNot):
            _put_attr(m.attr, NotPat(inner=ConstPat(value=m.value, by_identity=True)))
        elif isinstance(m, AttrNotIn):
            _put_attr(m.attr, NotPat(inner=InPat(values=m.values)))
        elif isinstance(m, HasTrait):
            extra_pats.append(TraitPat(trait=m.trait))
        elif isinstance(m, IsNoneMarker):
            extra_pats.append(ConstPat(value=None, by_identity=True))
        elif isinstance(m, IsNotNoneMarker):
            extra_pats.append(NotNonePat())
        elif isinstance(m, Pred):
            preds.append(m)
        else:
            raise TypeError(f'Unsupported Annotated pattern metadata: {m!r}')

    if extra_pred is not None:
        preds.append(Pred(fn=extra_pred, name=getattr(extra_pred, '__name__', 'pred')))

    has_op_structure = bool(attr_map) or args_pats is not None

    pat: Pat
    if not check_base_type:
        if has_op_structure:
            pat = OpPat(
                types=(),
                args=args_pats,
                attrs=tuple(sorted(attr_map.items())),
                exact_args=exact_args,
                commutative=commutative,
                exact_type=False,
                bind=bind,
            )
        else:
            pat = AnyPat(bind=bind)
    elif base_types is None or any(_is_wildcard_base(t) for t in base_types):
        if has_op_structure:
            check.arg(base_types is not None, 'Structured Op pattern requires a concrete base class annotation')
            pat = OpPat(
                types=check.not_none(base_types),
                args=args_pats,
                attrs=tuple(sorted(attr_map.items())),
                exact_args=exact_args,
                commutative=commutative,
                exact_type=False,
                bind=bind,
            )
        else:
            pat = AnyPat(bind=bind)
    elif has_op_structure:
        pat = OpPat(
            types=base_types,
            args=args_pats,
            attrs=tuple(sorted(attr_map.items())),
            exact_args=exact_args,
            commutative=commutative,
            exact_type=all(_is_leaf_type(t) for t in base_types),
            bind=bind,
        )
    else:
        pat = TypePat(
            types=base_types,
            exact=all(_is_leaf_type(t) for t in base_types),
            bind=bind,
        )

    if extra_pats:
        if isinstance(pat, AnyPat) and len(extra_pats) == 1:
            pat = _attach_root_bind(extra_pats[0], bind) if bind is not None else extra_pats[0]
        else:
            pat = AndPat(pats=(pat, *extra_pats))

    for p in preds:
        pat = PredPat(fn=p.fn, inner=pat, name=p.name or getattr(p.fn, '__name__', 'pred'))

    # Extractors wrap outside-in so `Annotated[BoxInt, STRIP_DUP]` runs `STRIP_DUP` first, then matches `BoxInt`.
    for ext in reversed(extractors):
        pat = ExtractPat(extractor=ext, inner=pat)

    return pat


def _attach_root_bind(pat: Pat, root_var: Var[ta.Any]) -> Pat:
    if isinstance(
        pat,
        (
            AnyPat,
            TypePat,
            ConstPat,
            InPat,
            OpPat,
            AttrPat,
            AndPat,
            NotPat,
            NotNonePat,
            TraitPat,
            PredPat,
            OrPat,
        ),
    ):
        return dc.replace(pat, bind=root_var)
    if isinstance(pat, ExtractPat):
        return dc.replace(pat, bind_raw=root_var)
    raise TypeError(pat)


def _get_root_bind(pat: Pat) -> Var[ta.Any] | None:
    if isinstance(pat, ExtractPat):
        return pat.bind_raw

    if isinstance(
        pat,
        (
            AnyPat,
            TypePat,
            ConstPat,
            InPat,
            OpPat,
            AttrPat,
            AndPat,
            NotPat,
            NotNonePat,
            TraitPat,
            PredPat,
            OrPat,
        ),
    ):
        return pat.bind

    raise TypeError(pat)


def _build_rule_from_pat(
        pat: Pat,
        fn: ta.Callable[..., ta.Any],
        *,
        pass_ctx: bool,
        priority: int,
        group: str,
        name: str,
        infallible: bool,
) -> Rule[ta.Any, ta.Any]:
    rule_name = name or getattr(fn, '__name__', '<rule>')
    sig = inspect.signature(fn, annotation_format=annotationlib.Format.FORWARDREF)
    params = list(sig.parameters.values())
    for p in params:
        if p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            raise TypeError(f'Rule {rule_name!r} may not use *args or **kwargs')

    try:
        hints = ta.get_type_hints(fn, include_extras=True)
    except (NameError, TypeError, AttributeError):
        hints = {}

    all_vars = collect_all_pat_vars(pat)
    by_name: dict[str, Var[ta.Any]] = {}
    for v in all_vars:
        if v.name in by_name and by_name[v.name] is not v:
            raise ValueError(f'Rule {rule_name!r}: distinct Var objects share duplicate name {v.name!r}')
        by_name[v.name] = v

    always_vars = collect_pat_vars(pat)

    start_idx = 1 if pass_ctx else 0
    if len(params) < start_idx:
        raise TypeError(f'Rule {rule_name!r}: expected at least {start_idx} parameter(s)')
    rest_params = params[start_idx:]

    # Detect Layer 2B `Match` mode: single non-ctx param annotated `Match`, or named `m` when no Var `'m'` exists.
    use_match_mode = False
    if len(rest_params) == 1:
        p0 = rest_params[0]
        h0 = hints.get(p0.name)
        if h0 is Match or (p0.name == 'm' and 'm' not in by_name):
            use_match_mode = True

    if use_match_mode:
        # In `Match` mode, pass every Var bound on every alternative.
        match_vars = tuple(v for v in all_vars if v in always_vars)
        return Rule(
            name=rule_name,
            pattern=pat,
            handler=fn,
            call_mode='match',
            param_vars=match_vars,
            pass_ctx=pass_ctx,
            priority=priority,
            group=group,
            infallible=infallible,
        )

    # Layer 2C-on-2B direct mode: bind parameters directly by matching Var names or `'op'` (root).
    param_vars: list[Var[ta.Any]] = []
    cur_pat = pat
    for p in rest_params:
        pname = p.name
        if pname in by_name:
            v = by_name[pname]
            if v not in always_vars:
                raise ValueError(
                    f'Rule {rule_name!r}: parameter {pname!r} is not bound on every branch of OrPat',
                )
            param_vars.append(v)
        elif pname == 'op':
            existing = _get_root_bind(cur_pat)
            if existing is not None:
                param_vars.append(existing)
            else:
                rv: Var[ta.Any] = Var('op')
                cur_pat = _attach_root_bind(cur_pat, rv)
                param_vars.append(rv)
        else:
            raise ValueError(
                f'Rule {rule_name!r}: parameter {pname!r} does not match any Var in pattern '
                f'(bound vars: {sorted(by_name)})',
            )

    return Rule(
        name=rule_name,
        pattern=cur_pat,
        handler=fn,
        call_mode='direct',
        param_vars=tuple(param_vars),
        pass_ctx=pass_ctx,
        priority=priority,
        group=group,
        infallible=infallible,
    )


def _key_const_pat(k: ta.Any) -> Pat:
    if _literal_by_identity(k):
        return ConstPat(value=k, by_identity=True)
    if isinstance(k, types.BuiltinFunctionType):
        # Bound C classmethods (e.g. `int.from_bytes`) allocate a fresh wrapper per lookup so `is` would fail,
        # while guarding exact `type(x) is BuiltinFunctionType` still blocks user-class `__eq__` spoofing.
        return AndPat(pats=(
            TypePat(types=(types.BuiltinFunctionType,), exact=True),
            ConstPat(value=k, by_identity=False),
        ))
    return ConstPat(value=k, by_identity=False)


def _wrap_dispatch_key(
        dispatch_by: DispatchBy,
        keys: tuple[ta.Any, ...],
        body_pat: Pat,
) -> Pat:
    check.arg(dispatch_by != 'type', 'Keyed rules require dispatch_by != "type"')
    check.arg(len(keys) > 0, 'Keyed rule requires at least one key')
    if len(keys) == 1:
        kpat: Pat = _key_const_pat(keys[0])
    elif any(_literal_by_identity(k) or isinstance(k, types.BuiltinFunctionType) for k in keys):
        kpat = OrPat(alts=tuple(_key_const_pat(k) for k in keys))
    else:
        kpat = InPat(values=keys)
    if dispatch_by == 'value':
        key_wrapped = kpat
    else:
        key_wrapped = kpat
        for attr in reversed(dispatch_by):
            key_wrapped = AttrPat(attr=attr, inner=key_wrapped)
    return AndPat(pats=(key_wrapped, body_pat))


def _rule_param_hints(
        fn: ta.Callable[..., ta.Any],
        param_names: ta.AbstractSet[str],
) -> dict[str, ta.Any]:
    """Resolve runtime type hints for matched rule parameters without evaluating `TYPE_CHECKING`-only ctx/return."""

    try:
        return ta.get_type_hints(fn, include_extras=True)
    except NameError:
        pass

    raw = annotationlib.get_annotations(fn, format=annotationlib.Format.FORWARDREF)
    gns = getattr(fn, '__globals__', None)
    out: dict[str, ta.Any] = {}
    for pname in param_names:
        if pname not in raw:
            continue
        val = raw[pname]
        if isinstance(val, str):
            val = eval(val, gns)  # noqa: S307
        elif isinstance(val, annotationlib.ForwardRef):
            val = val.evaluate(globals=gns)
        out[pname] = val
    return out


def _build_rule_from_annotations(
        fn: ta.Callable[..., ta.Any],
        *,
        pass_ctx: bool,
        attrs: ta.Mapping[str, ta.Any] | None,
        commutative: bool,
        exact_args: bool,
        priority: int,
        group: str,
        name: str,
        pred: ta.Callable[[ta.Any], bool] | None,
        infallible: bool,
        check_root_type: bool = True,
        dispatch_by: DispatchBy = 'type',
        dispatch_keys: tuple[ta.Any, ...] | None = None,
) -> Rule[ta.Any, ta.Any]:
    rule_name = name or getattr(fn, '__name__', '<rule>')
    sig = inspect.signature(fn, annotation_format=annotationlib.Format.FORWARDREF)
    params = list(sig.parameters.values())
    for p in params:
        if p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            raise TypeError(f'Rule {rule_name!r} may not use *args or **kwargs')

    start_idx = 1 if pass_ctx else 0
    if len(params) <= start_idx:
        raise TypeError(f'Rule {rule_name!r}: expected root node parameter after ctx')

    hints = _rule_param_hints(fn, frozenset(p.name for p in params[start_idx:]))

    root_param = params[start_idx]
    root_types: tuple[type, ...] | None = None
    root_markers: tuple[ta.Any, ...] = ()
    if check_root_type:
        if root_param.name not in hints:
            raise TypeError(f'Rule {rule_name!r}: root parameter {root_param.name!r} must have a type annotation')
        root_base_raw, root_markers = _unwrap_annotated(hints[root_param.name])
        root_types = _extract_class_tuple(root_base_raw)
        if root_types is None:
            raise TypeError(f'Rule {rule_name!r}: root parameter {root_param.name!r} cannot be Any/object')
    elif root_param.name in hints:
        root_base_raw, root_markers = _unwrap_annotated(hints[root_param.name])
        # Extract markers from Annotated[...] even when not checking the base type at runtime.
        if root_base_raw is not ta.Any and root_base_raw is not object:
            try:
                root_types = _extract_class_tuple(root_base_raw)
            except TypeError:
                root_types = None

    root_var: Var[ta.Any] = Var(root_param.name)
    param_vars: list[Var[ta.Any]] = [root_var]

    arg_params = params[start_idx + 1:]
    args_pats: list[Pat] | None = None
    if arg_params:
        args_pats = []
        for ap in arg_params:
            av: Var[ta.Any] = Var(ap.name)
            param_vars.append(av)
            if ap.name in hints:
                ab_raw, amarkers = _unwrap_annotated(hints[ap.name])
                ab_types = _extract_class_tuple(ab_raw)
                args_pats.append(_apply_markers(ab_types, amarkers, av))
            else:
                args_pats.append(AnyPat(bind=av))

    pat = _apply_markers(
        root_types,
        root_markers,
        root_var,
        extra_attrs=attrs,
        args_pats=tuple(args_pats) if args_pats is not None else None,
        exact_args=exact_args,
        commutative=commutative,
        extra_pred=pred,
        check_base_type=check_root_type,
    )

    if dispatch_keys is not None:
        pat = _wrap_dispatch_key(dispatch_by, dispatch_keys, pat)

    return Rule(
        name=rule_name,
        pattern=pat,
        handler=fn,
        call_mode='direct',
        param_vars=tuple(param_vars),
        pass_ctx=pass_ctx,
        priority=priority,
        group=group,
        infallible=infallible,
    )


# RuleBuilder


class RuleBuilder(ta.Generic[CtxT, ResT]):
    """
    Local builder for authoring modular rule groups and freezing them into an immutable `RuleSet`.

    Not a global registry: create one inside a module/factory function, register rules with `@rb.on`, `@rb.on_key`,
    `@rb.match`, or `rb.add`, and call `rb.build()` to return an immutable, composable `RuleSet`.
    """

    def __init__(
            self,
            *,
            name: str = '',
            group: str = '',
            pass_ctx: bool = True,
            infallible: bool = False,
            dispatch_by: str | tuple[str, ...] = 'type',
    ) -> None:
        super().__init__()

        self._name = name
        self._default_group = group
        self._pass_ctx = pass_ctx
        self._infallible = infallible
        self._dispatch_by = normalize_dispatch_by(dispatch_by)
        self._rules: list[Rule[CtxT, ResT]] = []

    @ta.overload
    def on(self, fn: FnT) -> FnT: ...

    @ta.overload
    def on(
        self,
        *,
        attrs: ta.Mapping[str, ta.Any] | None = None,
        commutative: bool = False,
        exact_args: bool = True,
        priority: int = 0,
        group: str = '',
        name: str = '',
        pred: ta.Callable[[ta.Any], bool] | None = None,
        infallible: bool | None = None,
    ) -> ta.Callable[[FnT], FnT]: ...

    def on(
            self,
            fn: ta.Any = None,
            *,
            attrs: ta.Mapping[str, ta.Any] | None = None,
            commutative: bool = False,
            exact_args: bool = True,
            priority: int = 0,
            group: str = '',
            name: str = '',
            pred: ta.Callable[[ta.Any], bool] | None = None,
            infallible: bool | None = None,
    ) -> ta.Any:
        """Register a Layer 2C annotation-driven rule (`def fn(ctx, op: SomeOp, a: ArgOp, ...)`)."""

        eff_infallible = self._infallible if infallible is None else infallible

        def _dec(target: FnT) -> FnT:
            rule = _build_rule_from_annotations(
                target,
                pass_ctx=self._pass_ctx,
                attrs=attrs,
                commutative=commutative,
                exact_args=exact_args,
                priority=priority,
                group=group or self._default_group,
                name=name,
                pred=pred,
                infallible=eff_infallible,
            )
            self._rules.append(rule)
            return target

        if fn is not None:
            return _dec(fn)
        return _dec

    def on_key(
            self,
            *keys: ta.Any,
            attrs: ta.Mapping[str, ta.Any] | None = None,
            commutative: bool = False,
            exact_args: bool = True,
            priority: int = 0,
            group: str = '',
            name: str = '',
            pred: ta.Callable[[ta.Any], bool] | None = None,
            infallible: bool | None = None,
            check_root_type: bool = False,
    ) -> ta.Callable[[FnT], FnT]:
        """Register a keyed Layer 2C rule for one or more root dispatch keys (`dispatch_by != 'type'`)."""

        check.arg(self._dispatch_by != 'type', 'on_key() requires dispatch_by != "type"')
        check.arg(len(keys) > 0, 'on_key() requires at least one key')
        eff_infallible = self._infallible if infallible is None else infallible

        def _dec(target: FnT) -> FnT:
            rule = _build_rule_from_annotations(
                target,
                pass_ctx=self._pass_ctx,
                attrs=attrs,
                commutative=commutative,
                exact_args=exact_args,
                priority=priority,
                group=group or self._default_group,
                name=name,
                pred=pred,
                infallible=eff_infallible,
                check_root_type=check_root_type,
                dispatch_by=self._dispatch_by,
                dispatch_keys=keys,
            )
            self._rules.append(rule)
            return target

        return _dec

    @ta.overload
    def on_default(self, fn: FnT) -> FnT: ...

    @ta.overload
    def on_default(
        self,
        *,
        attrs: ta.Mapping[str, ta.Any] | None = None,
        commutative: bool = False,
        exact_args: bool = True,
        priority: int = -1000,
        group: str = '',
        name: str = '',
        pred: ta.Callable[[ta.Any], bool] | None = None,
        infallible: bool | None = None,
        check_root_type: bool = False,
    ) -> ta.Callable[[FnT], FnT]: ...

    def on_default(
            self,
            fn: ta.Any = None,
            *,
            attrs: ta.Mapping[str, ta.Any] | None = None,
            commutative: bool = False,
            exact_args: bool = True,
            priority: int = -1000,
            group: str = '',
            name: str = '',
            pred: ta.Callable[[ta.Any], bool] | None = None,
            infallible: bool | None = None,
            check_root_type: bool = False,
    ) -> ta.Any:
        """Register a wildcard fallback rule (matches any root key / class, tried after higher-priority rules)."""

        eff_infallible = self._infallible if infallible is None else infallible

        def _dec(target: FnT) -> FnT:
            rule = _build_rule_from_annotations(
                target,
                pass_ctx=self._pass_ctx,
                attrs=attrs,
                commutative=commutative,
                exact_args=exact_args,
                priority=priority,
                group=group or self._default_group,
                name=name,
                pred=pred,
                infallible=eff_infallible,
                check_root_type=check_root_type,
            )
            self._rules.append(rule)
            return target

        if fn is not None:
            return _dec(fn)
        return _dec

    def match(
            self,
            pat: ta.Any,
            *,
            priority: int = 0,
            group: str = '',
            name: str = '',
            infallible: bool | None = None,
    ) -> ta.Callable[[FnT], FnT]:
        """Register a Layer 2C-on-2B rule matching an explicit `Pat` AST with typed direct or `Match` parameters."""

        coerced = to_pat(pat)
        eff_infallible = self._infallible if infallible is None else infallible

        def _dec(target: FnT) -> FnT:
            rule = _build_rule_from_pat(
                coerced,
                target,
                pass_ctx=self._pass_ctx,
                priority=priority,
                group=group or self._default_group,
                name=name,
                infallible=eff_infallible,
            )
            self._rules.append(rule)
            return target

        return _dec

    def add(
            self,
            pat: ta.Any,
            fn: ta.Callable[..., ta.Any],
            *,
            priority: int = 0,
            group: str = '',
            name: str = '',
            infallible: bool | None = None,
    ) -> None:
        """Register a Layer 2B `(pat, fn)` rule directly (works with `lambda ctx, m: ...` or typed functions)."""

        eff_infallible = self._infallible if infallible is None else infallible
        rule = _build_rule_from_pat(
            to_pat(pat),
            fn,
            pass_ctx=self._pass_ctx,
            priority=priority,
            group=group or self._default_group,
            name=name,
            infallible=eff_infallible,
        )
        self._rules.append(rule)

    def dispatch(
            self,
            cls: type | tuple[type, ...],
            fn: ta.Callable[..., ta.Any],
            *,
            priority: int = 0,
            group: str = '',
            name: str = '',
            infallible: bool | None = None,
            exact: bool = True,
    ) -> None:
        """Register a flat exact-root dispatch rule `(ctx, op)` without inspecting annotations."""

        eff_infallible = self._infallible if infallible is None else infallible
        rv: Var[ta.Any] = Var('op')
        rule: Rule[CtxT, ResT] = Rule(
            name=name or getattr(fn, '__name__', '<dispatch>'),
            pattern=op_pat(cls, bind=rv, exact_type=exact),
            handler=fn,
            call_mode='direct',
            param_vars=(rv,),
            pass_ctx=self._pass_ctx,
            priority=priority,
            group=group or self._default_group,
            infallible=eff_infallible,
        )
        self._rules.append(rule)

    def dispatch_key(
            self,
            key: ta.Any,
            fn: ta.Callable[..., ta.Any],
            *,
            priority: int = 0,
            group: str = '',
            name: str = '',
            infallible: bool | None = None,
    ) -> None:
        """Register a flat keyed dispatch rule `(ctx, op)` for a single dispatch key."""

        self.dispatch_keys((key,), fn, priority=priority, group=group, name=name, infallible=infallible)

    def dispatch_keys(
            self,
            keys: ta.Iterable[ta.Any],
            fn: ta.Callable[..., ta.Any],
            *,
            priority: int = 0,
            group: str = '',
            name: str = '',
            infallible: bool | None = None,
    ) -> None:
        """Register a flat keyed dispatch rule `(ctx, op)` for multiple dispatch keys."""

        eff_infallible = self._infallible if infallible is None else infallible
        key_tuple = tuple(keys)
        rv: Var[ta.Any] = Var('op')
        pat = _wrap_dispatch_key(self._dispatch_by, key_tuple, AnyPat(bind=rv))
        rule: Rule[CtxT, ResT] = Rule(
            name=name or getattr(fn, '__name__', '<dispatch>'),
            pattern=pat,
            handler=fn,
            call_mode='direct',
            param_vars=(rv,),
            pass_ctx=self._pass_ctx,
            priority=priority,
            group=group or self._default_group,
            infallible=eff_infallible,
        )
        self._rules.append(rule)

    def include(self, ruleset: RuleSet[CtxT, ResT]) -> None:
        if ruleset.dispatch_by != self._dispatch_by:
            raise ValueError(
                f'Cannot include RuleSet with dispatch_by={ruleset.dispatch_by!r} '
                f'into RuleBuilder with dispatch_by={self._dispatch_by!r}',
            )
        self._rules.extend(ruleset.rules)

    def build(self, name: str = '') -> RuleSet[CtxT, ResT]:
        return RuleSet(
            rules=tuple(self._rules),
            name=name or self._name,
            dispatch_by=self._dispatch_by,
        )
