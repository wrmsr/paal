"""
Layer 2C annotation-driven rules, Layer 2B registration, and immutable composable `RuleSet`.

Completely injector-oblivious: rule sets are pure immutable values passed via constructors and composed with
`RuleSet.of(...)` or `rs1 + rs2`. Zero source-file reading and zero AST parsing; Layer 2C inspects runtime type
annotations via `typing.get_type_hints(..., include_extras=True)` and `inspect.signature`.
"""
import inspect
import types
import typing as ta

from ...utils import check
from ...utils import dataclasses as dc
from .patterns import _WILDCARD_BASES
from .patterns import AnyPat
from .patterns import AttrEq
from .patterns import AttrIn
from .patterns import AttrIs
from .patterns import ConstOf
from .patterns import ConstPat
from .patterns import Extractor
from .patterns import ExtractPat
from .patterns import InPat
from .patterns import Match
from .patterns import ObjIs
from .patterns import OpPat
from .patterns import OrPat
from .patterns import Pat
from .patterns import Pred
from .patterns import PredPat
from .patterns import RepIs
from .patterns import TypePat
from .patterns import ValEq
from .patterns import ValIn
from .patterns import Var
from .patterns import _is_leaf_type
from .patterns import _literal_by_identity
from .patterns import collect_all_pat_vars
from .patterns import collect_pat_vars
from .patterns import op_pat
from .patterns import to_pat


CtxT = ta.TypeVar('CtxT')
ResT = ta.TypeVar('ResT')
FnT = ta.TypeVar('FnT', bound=ta.Callable[..., ta.Any])

CallMode: ta.TypeAlias = ta.Literal['direct', 'match']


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

    rules: tuple[Rule[CtxT, ResT], ...] = ()
    name: str = ''

    @classmethod
    def empty(cls, name: str = '') -> RuleSet[CtxT, ResT]:
        return cls(rules=(), name=name)

    @classmethod
    def of(
            cls,
            *items: Rule[CtxT, ResT] | RuleSet[CtxT, ResT],
            name: str = '',
    ) -> RuleSet[CtxT, ResT]:
        flat: list[Rule[CtxT, ResT]] = []
        for item in items:
            if isinstance(item, RuleSet):
                flat.extend(item.rules)
            else:
                flat.append(item)
        return cls(rules=tuple(flat), name=name)

    def __len__(self) -> int:
        return len(self.rules)

    def __iter__(self) -> ta.Iterator[Rule[CtxT, ResT]]:
        return iter(self.rules)

    def __add__(self, other: RuleSet[CtxT, ResT]) -> RuleSet[CtxT, ResT]:
        if not isinstance(other, RuleSet):
            return NotImplemented
        combined_name = f'{self.name}+{other.name}' if (self.name and other.name) else (self.name or other.name)
        return RuleSet(rules=(*self.rules, *other.rules), name=combined_name)

    def with_rule(self, rule: Rule[CtxT, ResT]) -> RuleSet[CtxT, ResT]:
        return RuleSet(rules=(*self.rules, rule), name=self.name)

    def without_group(self, group: str) -> RuleSet[CtxT, ResT]:
        return RuleSet(rules=tuple(r for r in self.rules if r.group != group), name=self.name)

    def without_name(self, name: str) -> RuleSet[CtxT, ResT]:
        return RuleSet(rules=tuple(r for r in self.rules if r.name != name), name=self.name)

    def filter(self, pred: ta.Callable[[Rule[CtxT, ResT]], bool]) -> RuleSet[CtxT, ResT]:
        return RuleSet(rules=tuple(r for r in self.rules if pred(r)), name=self.name)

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
) -> Pat:
    extractors: list[Extractor[ta.Any, ta.Any]] = []
    attr_map: dict[str, Pat] = {}
    preds: list[Pred] = []

    if extra_attrs:
        for k, v in extra_attrs.items():
            attr_map[k] = v if isinstance(v, Pat) else ConstPat(value=v, by_identity=_literal_by_identity(v))

    for m in markers:
        if isinstance(m, Extractor):
            extractors.append(m)
        elif isinstance(m, ValEq):
            attr_map['value'] = ConstPat(value=m.value, by_identity=_literal_by_identity(m.value))
        elif isinstance(m, ValIn):
            attr_map['value'] = InPat(values=m.values)
        elif isinstance(m, ObjIs):
            attr_map['obj'] = ConstPat(value=m.value, by_identity=True)
        elif isinstance(m, ConstOf):
            attr_map['obj'] = TypePat(types=m.types, exact=True)
        elif isinstance(m, RepIs):
            attr_map['rep'] = ConstPat(value=m.rep, by_identity=True)
        elif isinstance(m, AttrEq):
            attr_map[m.attr] = ConstPat(value=m.value, by_identity=False)
        elif isinstance(m, AttrIs):
            attr_map[m.attr] = ConstPat(value=m.value, by_identity=True)
        elif isinstance(m, AttrIn):
            attr_map[m.attr] = InPat(values=m.values)
        elif isinstance(m, Pred):
            preds.append(m)
        else:
            raise TypeError(f'Unsupported Annotated pattern metadata: {m!r}')

    if extra_pred is not None:
        preds.append(Pred(fn=extra_pred, name=getattr(extra_pred, '__name__', 'pred')))

    has_op_structure = bool(attr_map) or args_pats is not None

    pat: Pat
    if base_types is None or any(t in _WILDCARD_BASES for t in base_types):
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

    for p in preds:
        pat = PredPat(fn=p.fn, inner=pat, name=p.name or getattr(p.fn, '__name__', 'pred'))

    # Extractors wrap outside-in so `Annotated[BoxInt, STRIP_DUP]` runs `STRIP_DUP` first, then matches `BoxInt`.
    for ext in reversed(extractors):
        pat = ExtractPat(extractor=ext, inner=pat)

    return pat


def _attach_root_bind(pat: Pat, root_var: Var[ta.Any]) -> Pat:
    if isinstance(pat, AnyPat):
        return dc.replace(pat, bind=root_var)
    if isinstance(pat, TypePat):
        return dc.replace(pat, bind=root_var)
    if isinstance(pat, ConstPat):
        return dc.replace(pat, bind=root_var)
    if isinstance(pat, InPat):
        return dc.replace(pat, bind=root_var)
    if isinstance(pat, OpPat):
        return dc.replace(pat, bind=root_var)
    if isinstance(pat, ExtractPat):
        return dc.replace(pat, bind_raw=root_var)
    if isinstance(pat, PredPat):
        return dc.replace(pat, bind=root_var)
    if isinstance(pat, OrPat):
        return dc.replace(pat, bind=root_var)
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
    sig = inspect.signature(fn)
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
) -> Rule[ta.Any, ta.Any]:
    rule_name = name or getattr(fn, '__name__', '<rule>')
    sig = inspect.signature(fn)
    params = list(sig.parameters.values())
    for p in params:
        if p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            raise TypeError(f'Rule {rule_name!r} may not use *args or **kwargs')

    hints = ta.get_type_hints(fn, include_extras=True)
    start_idx = 1 if pass_ctx else 0
    if len(params) <= start_idx:
        raise TypeError(f'Rule {rule_name!r}: expected root node parameter after ctx')

    root_param = params[start_idx]
    if root_param.name not in hints:
        raise TypeError(f'Rule {rule_name!r}: root parameter {root_param.name!r} must have a type annotation')

    root_base_raw, root_markers = _unwrap_annotated(hints[root_param.name])
    root_types = _extract_class_tuple(root_base_raw)
    if root_types is None:
        raise TypeError(f'Rule {rule_name!r}: root parameter {root_param.name!r} cannot be Any/object')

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
    )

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

    Not a global registry: create one inside a module/factory function, register rules with `@rb.on`, `@rb.match`,
    or `rb.add`, and call `rb.build()` to return an immutable, composable `RuleSet`.
    """

    def __init__(
            self,
            *,
            name: str = '',
            group: str = '',
            pass_ctx: bool = True,
    ) -> None:
        super().__init__()

        self._name = name
        self._default_group = group
        self._pass_ctx = pass_ctx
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
        infallible: bool = False,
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
            infallible: bool = False,
    ) -> ta.Any:
        """Register a Layer 2C annotation-driven rule (`def fn(ctx, op: SomeOp, a: ArgOp, ...)`)."""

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
                infallible=infallible,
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
            infallible: bool = False,
    ) -> ta.Callable[[FnT], FnT]:
        """Register a Layer 2C-on-2B rule matching an explicit `Pat` AST with typed direct or `Match` parameters."""

        coerced = to_pat(pat)

        def _dec(target: FnT) -> FnT:
            rule = _build_rule_from_pat(
                coerced,
                target,
                pass_ctx=self._pass_ctx,
                priority=priority,
                group=group or self._default_group,
                name=name,
                infallible=infallible,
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
            infallible: bool = False,
    ) -> None:
        """Register a Layer 2B `(pat, fn)` rule directly (works with `lambda ctx, m: ...` or typed functions)."""

        rule = _build_rule_from_pat(
            to_pat(pat),
            fn,
            pass_ctx=self._pass_ctx,
            priority=priority,
            group=group or self._default_group,
            name=name,
            infallible=infallible,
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
            infallible: bool = False,
    ) -> None:
        """Register a flat exact-root dispatch rule `(ctx, op)` without inspecting annotations."""

        rv: Var[ta.Any] = Var('op')
        rule: Rule[CtxT, ResT] = Rule(
            name=name or getattr(fn, '__name__', '<dispatch>'),
            pattern=op_pat(cls, bind=rv),
            handler=fn,
            call_mode='direct',
            param_vars=(rv,),
            pass_ctx=self._pass_ctx,
            priority=priority,
            group=group or self._default_group,
            infallible=infallible,
        )
        self._rules.append(rule)

    def include(self, ruleset: RuleSet[CtxT, ResT]) -> None:
        self._rules.extend(ruleset.rules)

    def build(self, name: str = '') -> RuleSet[CtxT, ResT]:
        return RuleSet(rules=tuple(self._rules), name=name or self._name)
