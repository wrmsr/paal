"""
Maranget-style decision-tree IR and compiler for `RuleSet`.

Expands commutative and disjunctive patterns into flat conjunctive rows, buckets rules by exact root class (preserving
strict global priority order even in the presence of superclass/wildcard rules), and factors shared prefix tests into
linear-size, fallthrough-backtracking `SwitchNode` and `GuardNode` trees.
"""
import typing as ta

from ...utils import check
from ...utils import dataclasses as dc
from ...utils.abstract import Abstract
from ..ir.traits import OpTraits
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
from .rules import DispatchBy
from .rules import Rule
from .rules import RuleSet


##
# Path steps from root `op`


class Step(Abstract):
    __slots__ = ()


@dc.dataclass(frozen=True, slots=True)
class ArgStep(Step):
    index: int


@dc.dataclass(frozen=True, slots=True)
class AttrStep(Step):
    name: str


@dc.dataclass(frozen=True, slots=True)
class ExtractStep(Step):
    extractor: Extractor[ta.Any, ta.Any]


Path: ta.TypeAlias = tuple[Step, ...]
ROOT_PATH: Path = ()


# Atomic tests


class Test(Abstract):
    __slots__ = ()
    path: Path


@dc.dataclass(frozen=True, slots=True)
class TypeTest(Test):
    path: Path
    types: tuple[type, ...]
    exact: bool = True


@dc.dataclass(frozen=True, slots=True)
class LenTest(Test):
    path: Path
    op: ta.Literal['eq', 'ge']
    length: int


@dc.dataclass(frozen=True, slots=True, eq=False)
class ValTest(Test):
    path: Path
    op: ta.Literal['eq', 'is', 'in']
    value: ta.Any

    def __eq__(self, other: object) -> bool:
        if type(other) is not ValTest:
            return NotImplemented
        if self.path != other.path or self.op != other.op:
            return False
        if self.op == 'is':
            return self.value is other.value
        if self.op == 'eq':
            return type(self.value) is type(other.value) and (self.value is other.value or self.value == other.value)
        return self.value == other.value

    def __hash__(self) -> int:
        if self.op == 'is':
            return hash((self.path, 'is', id(self.value)))
        try:
            return hash((self.path, self.op, type(self.value), self.value))
        except TypeError:
            return hash((self.path, self.op, type(self.value)))


@dc.dataclass(frozen=True, slots=True)
class SameTest(Test):
    path: Path
    other: Path


@dc.dataclass(frozen=True, slots=True)
class NotNoneTest(Test):
    path: Path


@dc.dataclass(frozen=True, slots=True)
class PredTest(Test):
    path: Path
    fn: ta.Callable[[ta.Any], bool]
    name: str


@dc.dataclass(frozen=True, slots=True)
class TraitTest(Test):
    path: Path
    trait: OpTraits


@dc.dataclass(frozen=True, slots=True)
class NotTest(Test):
    path: Path
    inner: Test


# Decision-tree nodes (fallthrough semantics: return immediately on non-None, else fall through)


class DecisionNode(Abstract):
    __slots__ = ()


@dc.dataclass(frozen=True, slots=True)
class FailNode(DecisionNode):
    pass


@dc.dataclass(frozen=True, slots=True)
class TryActionNode(DecisionNode):
    rule_index: int
    arg_paths: tuple[Path, ...]
    infallible: bool
    fallthrough: DecisionNode


@dc.dataclass(frozen=True, slots=True)
class GuardNode(DecisionNode):
    test: Test
    body: DecisionNode
    fallthrough: DecisionNode


SwitchKind: ta.TypeAlias = ta.Literal['type_is', 'val_eq', 'val_is']


@dc.dataclass(frozen=True, slots=True)
class SwitchBranch:
    key: ta.Any
    body: DecisionNode


@dc.dataclass(frozen=True, slots=True)
class SwitchNode(DecisionNode):
    path: Path
    kind: SwitchKind
    branches: tuple[SwitchBranch, ...] = dc.field() | dc.field_options(repr_fn='short')
    fallthrough: DecisionNode = dc.field() | dc.field_options(repr_fn='short')


@dc.dataclass(frozen=True, slots=True)
class CompiledRuleTree:
    name: str
    rules: tuple[Rule[ta.Any, ta.Any], ...] = dc.field() | dc.field_options(repr_fn='short')
    root_trees: tuple[tuple[ta.Any, DecisionNode], ...] = dc.field() | dc.field_options(repr_fn='short')
    fallback_tree: DecisionNode | None = dc.field() | dc.field_options(repr_fn='short')
    dispatch_by: DispatchBy = 'type'


# Pattern expansion into flat conjunctive rows


@dc.dataclass(frozen=True, slots=True)
class _Row:
    tests: tuple[Test, ...]
    arg_paths: tuple[Path, ...]
    rule_index: int
    infallible: bool
    root_types: tuple[type, ...] | None
    root_exact: bool


def _bind_var(
        binds: dict[Var[ta.Any], Path],
        tests: list[Test],
        v: Var[ta.Any] | None,
        path: Path,
) -> None:
    if v is None:
        return
    prev = binds.get(v)
    if prev is None:
        binds[v] = path
    elif prev != path:
        tests.append(SameTest(path=path, other=prev))


def _expand_pat(
        pat: Pat,
        path: Path,
        tests: list[Test],
        binds: dict[Var[ta.Any], Path],
) -> list[tuple[list[Test], dict[Var[ta.Any], Path]]]:
    if isinstance(pat, AnyPat):
        t2 = list(tests)
        b2 = dict(binds)
        _bind_var(b2, t2, pat.bind, path)
        return [(t2, b2)]

    if isinstance(pat, TypePat):
        t2 = [*tests, TypeTest(path=path, types=pat.types, exact=pat.exact)]
        b2 = dict(binds)
        _bind_var(b2, t2, pat.bind, path)
        return [(t2, b2)]

    if isinstance(pat, ConstPat):
        op_k: ta.Literal['eq', 'is'] = 'is' if pat.by_identity else 'eq'
        t2 = [*tests, ValTest(path=path, op=op_k, value=pat.value)]
        b2 = dict(binds)
        _bind_var(b2, t2, pat.bind, path)
        return [(t2, b2)]

    if isinstance(pat, InPat):
        t2 = [*tests, ValTest(path=path, op='in', value=pat.values)]
        b2 = dict(binds)
        _bind_var(b2, t2, pat.bind, path)
        return [(t2, b2)]

    if isinstance(pat, NotNonePat):
        t2 = [*tests, NotNoneTest(path=path)]
        b2 = dict(binds)
        _bind_var(b2, t2, pat.bind, path)
        return [(t2, b2)]

    if isinstance(pat, TraitPat):
        t2 = [*tests, TraitTest(path=path, trait=pat.trait)]
        b2 = dict(binds)
        _bind_var(b2, t2, pat.bind, path)
        return [(t2, b2)]

    if isinstance(pat, AttrPat):
        t2 = list(tests)
        b2 = dict(binds)
        _bind_var(b2, t2, pat.bind, path)
        attr_p: Path = (*path, AttrStep(pat.attr))
        return _expand_pat(pat.inner, attr_p, t2, b2)

    if isinstance(pat, AndPat):
        t2 = list(tests)
        b2 = dict(binds)
        _bind_var(b2, t2, pat.bind, path)
        cur_and: list[tuple[list[Test], dict[Var[ta.Any], Path]]] = [(t2, b2)]
        for sub_p in pat.pats:
            nxt_and: list[tuple[list[Test], dict[Var[ta.Any], Path]]] = []
            for ct, cb in cur_and:
                nxt_and.extend(_expand_pat(sub_p, path, ct, cb))
            cur_and = nxt_and
        return cur_and

    if isinstance(pat, NotPat):
        inner_arms = _expand_pat(pat.inner, path, [], {})
        if len(inner_arms) != 1 or len(inner_arms[0][0]) != 1:
            raise ValueError(
                f'NotPat requires a single-test atomic inner pattern, got {pat.inner!r} '
                f'({len(inner_arms)} arm(s))',
            )
        inner_t = inner_arms[0][0][0]
        t2 = [*tests, NotTest(path=inner_t.path, inner=inner_t)]
        b2 = dict(binds)
        _bind_var(b2, t2, pat.bind, path)
        return [(t2, b2)]

    if isinstance(pat, ExtractPat):
        t2 = list(tests)
        b2 = dict(binds)
        _bind_var(b2, t2, pat.bind_raw, path)
        epath: Path = (*path, ExtractStep(pat.extractor))
        if pat.extractor.fallible:
            t2.append(NotNoneTest(path=epath))
        return _expand_pat(pat.inner, epath, t2, b2)

    if isinstance(pat, PredPat):
        arms = _expand_pat(pat.inner, path, tests, binds)
        out_p: list[tuple[list[Test], dict[Var[ta.Any], Path]]] = []
        for at, ab in arms:
            _bind_var(ab, at, pat.bind, path)
            at.append(PredTest(path=path, fn=pat.fn, name=pat.name))
            out_p.append((at, ab))
        return out_p

    if isinstance(pat, OrPat):
        out_o: list[tuple[list[Test], dict[Var[ta.Any], Path]]] = []
        for alt in pat.alts:
            for at, ab in _expand_pat(alt, path, tests, binds):
                _bind_var(ab, at, pat.bind, path)
                out_o.append((at, ab))
        return out_o

    if isinstance(pat, OpPat):
        t2 = [*tests, TypeTest(path=path, types=pat.types, exact=pat.exact_type)] if pat.types else list(tests)
        b2 = dict(binds)
        _bind_var(b2, t2, pat.bind, path)

        cur: list[tuple[list[Test], dict[Var[ta.Any], Path]]] = [(t2, b2)]

        for attr_name, attr_pat in pat.attrs:
            ap: Path = (*path, AttrStep(attr_name))
            nxt: list[tuple[list[Test], dict[Var[ta.Any], Path]]] = []
            for ct, cb in cur:
                nxt.extend(_expand_pat(attr_pat, ap, ct, cb))
            cur = nxt

        if pat.args is not None:
            len_op: ta.Literal['eq', 'ge'] = 'eq' if pat.exact_args else 'ge'
            lt = LenTest(path=path, op=len_op, length=len(pat.args))
            cur = [([*ct, lt], cb) for ct, cb in cur]

            arg_orders: list[tuple[Pat, ...]] = [pat.args]
            if pat.commutative and len(pat.args) == 2 and pat.args[0] != pat.args[1]:
                arg_orders.append((pat.args[1], pat.args[0]))

            nxt_all: list[tuple[list[Test], dict[Var[ta.Any], Path]]] = []
            for order in arg_orders:
                sub = cur
                for idx, arg_p in enumerate(order):
                    step_p: Path = (*path, ArgStep(idx))
                    nxt2: list[tuple[list[Test], dict[Var[ta.Any], Path]]] = []
                    for ct, cb in sub:
                        nxt2.extend(_expand_pat(arg_p, step_p, ct, cb))
                    sub = nxt2
                nxt_all.extend(sub)
            cur = nxt_all

        if pat.pred is not None:
            pname = getattr(pat.pred, '__name__', 'pred')
            cur = [([*ct, PredTest(path=path, fn=pat.pred, name=pname)], cb) for ct, cb in cur]

        return cur

    raise TypeError(pat)


def _dedup_tests(tests: ta.Sequence[Test]) -> tuple[Test, ...]:
    seen: set[Test] = set()
    out: list[Test] = []
    for t in tests:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return tuple(out)


def _leaf_subclasses(cls: type) -> list[type]:
    subs: list[type] = cls.__subclasses__()
    if not subs:
        return [cls]
    out: list[type] = []
    for s in subs:
        out.extend(_leaf_subclasses(s))
    return out


# Decision-tree factoring


def _path_is_prefix(prefix: Path, full: Path) -> bool:
    return len(prefix) < len(full) and full[:len(prefix)] == prefix


def _test_is_ready(t: Test, pending: tuple[Test, ...]) -> bool:
    """
    A test `t` is ready when no earlier prerequisite test in `pending` guards its path (or `t.other` for `SameTest`).
    """

    inner = t.inner if isinstance(t, NotTest) else t
    paths_to_check = (inner.path, inner.other) if isinstance(inner, SameTest) else (t.path,)
    for p in paths_to_check:
        for other in pending:
            if other is t:
                continue
            if _path_is_prefix(other.path, p):
                # Prerequisite type/len/not-none test on an ancestor path must run before dereferencing `p`.
                if isinstance(other, (TypeTest, LenTest, NotNoneTest)):
                    return False
            elif other.path == p:
                # On the same path: TypeTest/NotNoneTest must run before ValTest/LenTest/SameTest/PredTest/TraitTest;
                # PredTest always runs after structural tests on the same path.
                if (
                    isinstance(other, (TypeTest, NotNoneTest)) and
                    not isinstance(t, (TypeTest, NotNoneTest)) and
                    not (isinstance(t, NotTest) and isinstance(t.inner, (TypeTest, NotNoneTest)))
                ):
                    return False
                if isinstance(inner, PredTest) and not isinstance(other, PredTest):
                    return False
    return True


def _test_cost(t: Test) -> int:
    if isinstance(t, LenTest):
        return 0
    if isinstance(t, ValTest):
        return 1 if t.op in ('is', 'eq') else 4
    if isinstance(t, TypeTest):
        return 2 if (t.exact and len(t.types) == 1) else 3
    if isinstance(t, (NotNoneTest, TraitTest)):
        return 2
    if isinstance(t, SameTest):
        return 3
    if isinstance(t, NotTest):
        return _test_cost(t.inner)
    if isinstance(t, PredTest):
        return 5
    return 6


def _path_is_pure(path: Path) -> bool:
    return all(not isinstance(s, ExtractStep) or s.extractor.pure for s in path)


def _switch_discriminator(t: Test) -> tuple[Path, SwitchKind, ta.Any] | None:
    if isinstance(t, TypeTest) and t.exact and len(t.types) == 1:
        return (t.path, 'type_is', t.types[0])
    if isinstance(t, ValTest) and t.op == 'is':
        return (t.path, 'val_is', t.value)
    if isinstance(t, ValTest) and t.op == 'eq':
        try:
            hash(t.value)
        except TypeError:
            return None
        return (t.path, 'val_eq', t.value)
    return None


def _switch_key_hash(kind: SwitchKind, val: ta.Any) -> ta.Any:
    # Identity switches (`type_is`/`val_is`) are pairwise disjoint iff object identities differ (so two distinct
    # equal tuples or custom `__eq__` values never collapse into one branch). Equality switches (`val_eq`) are
    # pairwise disjoint only across distinct `==` equivalence classes (so `1`, `1.0`, and `True` share one branch
    # rather than letting a fallible `if x == 1:` shadow `elif x == 1.0:`).
    if kind in ('type_is', 'val_is'):
        return id(val)
    return val


def _strip_test(row: _Row, target: Test) -> _Row:
    return _Row(
        tests=tuple(t for t in row.tests if t != target),
        arg_paths=row.arg_paths,
        rule_index=row.rule_index,
        infallible=row.infallible,
        root_types=row.root_types,
        root_exact=row.root_exact,
    )


def _compile_rows(rows: ta.Sequence[_Row]) -> DecisionNode:
    if not rows:
        return FailNode()

    first = rows[0]
    if not first.tests:
        ft = FailNode() if (first.infallible or len(rows) == 1) else _compile_rows(rows[1:])
        return TryActionNode(
            rule_index=first.rule_index,
            arg_paths=first.arg_paths,
            infallible=first.infallible,
            fallthrough=ft,
        )

    ready = [t for t in first.tests if _test_is_ready(t, first.tests)]
    if not ready:
        # Defensive fallback: pick first remaining test if any cyclic edge occurs.
        ready = [first.tests[0]]

    # First hoist any cheap unanimous ready guard shared across ALL rows (avoids repeating e.g. `op.maybe_null is False`
    # inside every branch of a downstream SwitchNode).
    if len(rows) >= 2:
        best_unanimous: tuple[int, Test] | None = None
        for t in ready:
            cost = _test_cost(t)
            if cost > 3 or not _path_is_pure(t.path):
                continue
            if all(t in r.tests and _test_is_ready(t, r.tests) for r in rows):
                if best_unanimous is None or cost < best_unanimous[0]:
                    best_unanimous = (cost, t)
        if best_unanimous is not None:
            chosen_u = best_unanimous[1]
            body_rows = [_strip_test(r, chosen_u) for r in rows]
            return GuardNode(
                test=chosen_u,
                body=_compile_rows(body_rows),
                fallthrough=FailNode(),
            )

    # Score candidate ready tests: prefer switchable discriminators partitioning multiple rows, then shared prefixes.
    best_switch: tuple[int, int, Path, SwitchKind, int] | None = None  # (-distinct, cost, path, kind, prefix_len)
    for t in ready:
        disc = _switch_discriminator(t)
        if disc is None:
            continue
        d_path, d_kind, _ = disc
        prefix_len = 0
        distinct: set[ta.Any] = set()
        for r in rows:
            matched_t: Test | None = None
            for rt in r.tests:
                rd = _switch_discriminator(rt)
                if rd is not None and rd[0] == d_path and rd[1] == d_kind and _test_is_ready(rt, r.tests):
                    matched_t = rt
                    distinct.add(_switch_key_hash(d_kind, rd[2]))
                    break
            if matched_t is None:
                break
            prefix_len += 1

        if len(distinct) >= 2 and prefix_len >= 2:
            cand = (-len(distinct), _test_cost(t), d_path, d_kind, prefix_len)
            if best_switch is None or cand[:2] < best_switch[:2] or (
                    cand[:2] == best_switch[:2] and cand[4] > best_switch[4]
            ):
                best_switch = cand

    if best_switch is not None:
        _, _, s_path, s_kind, k = best_switch
        grouped: dict[ta.Any, tuple[ta.Any, list[_Row]]] = {}
        for r in rows[:k]:
            found_t: Test | None = None
            found_val: ta.Any = None
            for rt in r.tests:
                rd = _switch_discriminator(rt)
                if rd is not None and rd[0] == s_path and rd[1] == s_kind and _test_is_ready(rt, r.tests):
                    found_t = rt
                    found_val = rd[2]
                    break
            check.not_none(found_t)
            hk = _switch_key_hash(s_kind, found_val)
            if hk not in grouped:
                grouped[hk] = (found_val, [])
            grouped[hk][1].append(_strip_test(r, check.not_none(found_t)))

        branches = tuple(
            SwitchBranch(key=val, body=_compile_rows(brows))
            for val, brows in grouped.values()
        )
        return SwitchNode(
            path=s_path,
            kind=s_kind,
            branches=branches,
            fallthrough=_compile_rows(rows[k:]),
        )

    # Otherwise choose the ready test with lowest cost (tie-broken by longest shared contiguous prefix).
    best_guard: tuple[int, int, Test, int] | None = None  # (cost, -prefix_len, test, prefix_len)
    for t in ready:
        prefix_len = 0
        for r in rows:
            if t in r.tests and _test_is_ready(t, r.tests):
                prefix_len += 1
            else:
                break
        cand_g = (_test_cost(t), -prefix_len, t, prefix_len)
        if best_guard is None or cand_g[:2] < best_guard[:2]:
            best_guard = cand_g

    bg = check.not_none(best_guard)
    chosen_t = bg[2]
    k_g = bg[3]
    body_rows = [_strip_test(r, chosen_t) for r in rows[:k_g]]
    return GuardNode(
        test=chosen_t,
        body=_compile_rows(body_rows),
        fallthrough=_compile_rows(rows[k_g:]),
    )


# Top-level RuleSet -> CompiledRuleTree compiler


def _compile_keyed_ruleset(
        ruleset: RuleSet[ta.Any, ta.Any],
        ordered: tuple[Rule[ta.Any, ta.Any], ...],
) -> CompiledRuleTree:
    dispatch_by = ruleset.dispatch_by
    dispatch_path: Path = ROOT_PATH if dispatch_by == 'value' else tuple(AttrStep(a) for a in dispatch_by)

    # Expand every rule into rows tagged with their extracted dispatch key(s) (or `None` for wildcard rows).
    keyed_rows: list[tuple[_Row, tuple[ta.Any, ...] | None, Test | None]] = []
    root_keys_order: list[ta.Any] = []
    root_keys_seen: dict[ta.Any, type] = {}

    def _register_key(k: ta.Any) -> None:
        if k in root_keys_seen:
            prev_tp = root_keys_seen[k]
            if (prev_tp is bool) != (type(k) is bool):
                raise ValueError(
                    f'RuleSet {ruleset.name!r} mixes colliding bool and int dispatch keys ({k!r})',
                )
            return
        root_keys_seen[k] = type(k)
        root_keys_order.append(k)

    for ridx, rule in enumerate(ordered):
        arms = _expand_pat(rule.pattern, ROOT_PATH, [], {})
        for raw_tests, binds in arms:
            tests = _dedup_tests(raw_tests)
            arg_paths = tuple(binds[v] for v in rule.param_vars)

            key_test: ValTest | None = None
            row_keys: tuple[ta.Any, ...] | None = None
            for t in tests:
                if isinstance(t, ValTest) and t.path == dispatch_path and t.op in ('eq', 'is', 'in'):
                    cand_keys = tuple(t.value) if t.op == 'in' else (t.value,)
                    try:
                        for ck in cand_keys:
                            hash(ck)
                    except TypeError:
                        continue
                    key_test = t
                    row_keys = cand_keys
                    break

            row = _Row(
                tests=tests,
                arg_paths=arg_paths,
                rule_index=ridx,
                infallible=rule.infallible,
                root_types=None,
                root_exact=False,
            )
            keyed_rows.append((row, row_keys, key_test))
            if row_keys is not None:
                for k in row_keys:
                    _register_key(k)

    root_trees: list[tuple[ta.Any, DecisionNode]] = []
    for k in root_keys_order:
        bucket: list[_Row] = []
        for row, rkeys, ktest in keyed_rows:
            if rkeys is None:
                bucket.append(row)
            elif any(rk is k or (rk == k and (type(rk) is bool) == (type(k) is bool)) for rk in rkeys):
                # Python dict lookup matches by `__hash__`/`__eq__`, NOT `is`: keep identity tests in the bucket
                # so colliding equal values (e.g. `1` vs `True`, distinct equal tuples, or custom metaclasses
                # with `__eq__`) cannot falsely match an `is_pat(...)` / identity-keyed rule.
                if isinstance(ktest, ValTest) and ktest.op == 'is':
                    bucket.append(row)
                else:
                    stripped = tuple(t for t in row.tests if t != ktest)
                    bucket.append(_Row(
                        tests=stripped,
                        arg_paths=row.arg_paths,
                        rule_index=row.rule_index,
                        infallible=row.infallible,
                        root_types=None,
                        root_exact=False,
                    ))
        if bucket:
            root_trees.append((k, _compile_rows(bucket)))

    fallback_rows = [row for row, rkeys, _ in keyed_rows if rkeys is None]
    fallback_tree = _compile_rows(fallback_rows) if fallback_rows else None

    return CompiledRuleTree(
        name=ruleset.name,
        rules=ordered,
        root_trees=tuple(root_trees),
        fallback_tree=fallback_tree,
        dispatch_by=dispatch_by,
    )


def compile_ruleset(ruleset: RuleSet[ta.Any, ta.Any]) -> CompiledRuleTree:
    """Compile a `RuleSet` into per-root factored decision trees (preserving strict priority order)."""

    ordered = ruleset.ordered_rules()
    if ruleset.dispatch_by != 'type':
        return _compile_keyed_ruleset(ruleset, ordered)
    all_rows: list[_Row] = []

    for ridx, rule in enumerate(ordered):
        arms = _expand_pat(rule.pattern, ROOT_PATH, [], {})
        for raw_tests, binds in arms:
            tests = _dedup_tests(raw_tests)
            arg_paths = tuple(binds[v] for v in rule.param_vars)

            # Determine root type constraint if present.
            root_types: tuple[type, ...] | None = None
            root_exact = False
            for t in tests:
                if isinstance(t, TypeTest) and t.path == ROOT_PATH:
                    root_types = t.types
                    root_exact = t.exact
                    break

            all_rows.append(_Row(
                tests=tests,
                arg_paths=arg_paths,
                rule_index=ridx,
                infallible=rule.infallible,
                root_types=root_types,
                root_exact=root_exact,
            ))

    # Collect all concrete root classes appearing across exact-root rules (and leaf subclasses of non-exact root rules).
    root_classes_order: list[type] = []
    root_classes_seen: set[type] = set()

    def _add_root(cls: type) -> None:
        if cls not in root_classes_seen:
            root_classes_seen.add(cls)
            root_classes_order.append(cls)

    for row in all_rows:
        if row.root_types is not None:
            for cls in row.root_types:
                if row.root_exact:
                    _add_root(cls)
                else:
                    for leaf in _leaf_subclasses(cls):
                        _add_root(leaf)

    # Build per-root buckets preserving exact global row order (so wildcard/base rules never reorder past exact rules).
    root_trees: list[tuple[type, DecisionNode]] = []
    for cls in root_classes_order:
        bucket: list[_Row] = []
        for row in all_rows:
            if row.root_types is None:
                bucket.append(row)
            elif row.root_exact:
                if cls in row.root_types:
                    # Strip redundant root TypeTest since the outer dispatch guarantees `type(op) is cls`.
                    stripped = tuple(
                        t for t in row.tests
                        if not (isinstance(t, TypeTest) and t.path == ROOT_PATH)
                    )
                    bucket.append(_Row(
                        tests=stripped,
                        arg_paths=row.arg_paths,
                        rule_index=row.rule_index,
                        infallible=row.infallible,
                        root_types=(cls,),
                        root_exact=True,
                    ))
            elif issubclass(cls, row.root_types):
                stripped = tuple(
                    t for t in row.tests
                    if not (isinstance(t, TypeTest) and t.path == ROOT_PATH)
                )
                bucket.append(_Row(
                    tests=stripped,
                    arg_paths=row.arg_paths,
                    rule_index=row.rule_index,
                    infallible=row.infallible,
                    root_types=(cls,),
                    root_exact=True,
                ))

        if bucket:
            root_trees.append((cls, _compile_rows(bucket)))

    # Fallback tree handles wildcard or non-exact superclass rules for types not present in `root_trees`.
    fallback_rows = [row for row in all_rows if row.root_types is None or not row.root_exact]
    fallback_tree = _compile_rows(fallback_rows) if fallback_rows else None

    return CompiledRuleTree(
        name=ruleset.name,
        rules=ordered,
        root_trees=tuple(root_trees),
        fallback_tree=fallback_tree,
    )
