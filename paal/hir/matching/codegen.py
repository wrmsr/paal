"""
pregen-ready Python source code generator for `CompiledRuleTree`, built on `paal.utils.pygen`.

Generates small, flat, JIT-friendly per-root-Op Python functions (`def _match_<OpName>(ctx, op): ...`) using exact
`type(x) is _T_Cls` checks, hoisted path locals, `SwitchNode` `if`/`elif` chains, direct positional calls for Layer 2C
rules, and zero-dict `Match` construction for Layer 2B rules.
"""
import enum
import hashlib
import typing as ta

from ...utils import check
from ...utils import dataclasses as dc
from ...utils.pygen import PREGEN_HEADER_LINES
from ...utils.pygen import BindingTable
from ...utils.pygen import ImportBinding
from ...utils.pygen import PyWriter
from ...utils.pygen import render_binding_imports
from ...utils.pygen import sanitize_ident
from ..ir.optraits import op_traits
from ..ir.traits import OpTraits
from .keys import matcher_implementation_key
from .patterns import Match
from .rules import DispatchBy
from .rules import Rule
from .tree import ROOT_PATH
from .tree import ArgStep
from .tree import AttrStep
from .tree import CompiledRuleTree
from .tree import DecisionNode
from .tree import ExtractStep
from .tree import FailNode
from .tree import GuardNode
from .tree import LenTest
from .tree import NotNoneTest
from .tree import NotTest
from .tree import Path
from .tree import PredTest
from .tree import SameTest
from .tree import SwitchNode
from .tree import Test
from .tree import TraitTest
from .tree import TryActionNode
from .tree import TypeTest
from .tree import ValTest


##


BindingEntry: ta.TypeAlias = ImportBinding


@dc.dataclass(frozen=True, slots=True)
class RootFunctionSpec:
    """Dispatch specification for one exact root key (class, value, or attribute value)."""

    root_key: ta.Any
    key_expr: str
    fn_name: str
    source: str | None  # None when dispatching directly to a bound rule handler symbol
    direct_sym: str | None = None

    @property
    def root_cls(self) -> type:
        return self.root_key


@dc.dataclass(frozen=True, slots=True)
class CompiledSource:
    """
    Deterministic generated Python source + symbol manifest for a compiled `RuleSet`.

    Can be executed dynamically at boot (`runtime.py`) or rendered to a standalone `.py` file via
    `render_pregen_module()` for build-time compilation.
    """

    name: str
    fingerprint: str
    trace: bool
    rule_names: tuple[str, ...]
    root_specs: tuple[RootFunctionSpec, ...]
    bindings: tuple[ImportBinding, ...]
    fallback_fn_name: str | None
    fallback_source: str | None
    module_source: str
    dispatch_by: DispatchBy = 'type'

    def render_pregen_module(self, *, target_module: str | None = None) -> str:
        """
        Render a standalone importable Python module for build-time compilation.

        When `target_module` is provided, bindings within the same top-level package (e.g. `paal.*`) are rendered as
        relative imports separated from stdlib/external imports by a blank line. Raises `ValueError` if any bound
        handler, type, or value is a non-importable local object/lambda.
        """

        w = PyWriter()
        for line in PREGEN_HEADER_LINES:
            w.line(line)
        w.line(f'"""Prebuilt compiled matcher for {self.name!r} (fingerprint={self.fingerprint[:16]})."""')
        render_binding_imports(
            w,
            self.bindings,
            context_name=self.name,
            target_module=target_module,
            extra_stdlib_imports=('import typing as ta',),
        )
        w.blanks(2)
        w.line('##')
        w.blanks(2)
        w.line(f'MATCHER_NAME: str = {self.name!r}')
        w.line(f'IMPLEMENTATION_KEY: str = {matcher_implementation_key()!r}')
        w.line(f'FINGERPRINT: str = {self.fingerprint!r}')
        w.line(f'DISPATCH_BY: ta.Any = {self.dispatch_by!r}')
        if self.rule_names:
            with w.parens('RULE_NAMES: tuple[str, ...] = (', ')'):
                for rn in self.rule_names:
                    w.line(f'{rn!r},')
        else:
            w.line('RULE_NAMES: tuple[str, ...] = ()')
        if self.module_source:
            w.blanks(2)
            w.embed(self.module_source.splitlines())
        w.blanks(2)
        key_tp = 'type' if self.dispatch_by == 'type' else 'ta.Any'
        with w.parens(f'DISPATCH: ta.Mapping[{key_tp}, ta.Callable[..., ta.Any]] = frozendict({{', '})'):
            for spec in self.root_specs:
                target = spec.direct_sym if spec.direct_sym is not None else spec.fn_name
                w.line(f'{spec.key_expr}: {target},')
        w.line(f'FALLBACK = {self.fallback_fn_name or "None"}')
        return w.render() + '\n'


##


class _FnEmitter:
    """Emits one flat Python matcher function from a `DecisionNode` using `PyWriter`."""

    def __init__(
            self,
            fn_name: str,
            rules: tuple[Rule[ta.Any, ta.Any], ...],
            bindings: BindingTable,
            *,
            pass_ctx: bool,
            trace: bool,
    ) -> None:
        super().__init__()

        self._fn_name = fn_name
        self._rules = rules
        self._bindings = bindings
        self._pass_ctx = pass_ctx
        self._trace = trace
        self._tmp_idx = 0
        self._w = PyWriter()

    def _fresh(self, prefix: str = 'v') -> str:
        name = f'_{prefix}{self._tmp_idx}'
        self._tmp_idx += 1
        return name

    def _ensure_args(
            self,
            path: Path,
            env: dict[Path, str],
            args_env: dict[Path, str],
    ) -> str:
        existing = args_env.get(path)
        if existing is not None:
            return existing
        base_var = self._ensure_path(path, env, args_env)
        avar = self._fresh('args')
        self._w.line(f'{avar} = {base_var}.args')
        args_env[path] = avar
        return avar

    def _ensure_path(
            self,
            path: Path,
            env: dict[Path, str],
            args_env: dict[Path, str],
    ) -> str:
        existing = env.get(path)
        if existing is not None:
            return existing
        check.arg(len(path) > 0)
        parent = path[:-1]
        step = path[-1]
        if isinstance(step, ArgStep):
            avar = self._ensure_args(parent, env, args_env)
            var_name = self._fresh('a')
            self._w.line(f'{var_name} = {avar}[{step.index}]')
            env[path] = var_name
            return var_name
        if isinstance(step, AttrStep):
            pvar = self._ensure_path(parent, env, args_env)
            var_name = self._fresh('f')
            self._w.line(f'{var_name} = {pvar}.{step.name}')
            env[path] = var_name
            return var_name
        if isinstance(step, ExtractStep):
            pvar = self._ensure_path(parent, env, args_env)
            ext = step.extractor
            ext_sym = self._bindings.bind('ext', ext.name, ext.fn)
            var_name = self._fresh('e')
            if ext.identity_unless_type is not None:
                tsym = self._bindings.bind_type(ext.identity_unless_type)
                self._w.line(f'{var_name} = {ext_sym}({pvar}) if type({pvar}) is {tsym} else {pvar}')
            else:
                self._w.line(f'{var_name} = {ext_sym}({pvar})')
            env[path] = var_name
            return var_name
        raise TypeError(step)

    def _render_trait_mask(self, trait: OpTraits) -> str:
        bits = list(trait)
        if not bits:
            return '0'
        syms = [self._bindings.bind_value(b) for b in bits]
        if len(syms) == 1:
            return syms[0]
        return '(' + ' | '.join(syms) + ')'

    def _bind_identity(self, val: ta.Any) -> str:
        # Only `None`, `True`, and `False` are guaranteed singletons safe to inline as literals for `is`.
        # Any other value (e.g. `float`, `int`, `str`, `tuple`) must bind the exact object reference.
        if val is None or type(val) is bool:
            return repr(val)
        if isinstance(val, type):
            return self._bindings.bind_type(val)
        if isinstance(val, enum.Enum) and val.name and val.name.isidentifier():
            return self._bindings.bind('E', f'{type(val).__name__}_{val.name}', val)
        return self._bindings.bind('C', _key_hint(val), val)

    def _render_test(
            self,
            t: Test,
            env: dict[Path, str],
            args_env: dict[Path, str],
    ) -> str:
        if isinstance(t, LenTest):
            avar = self._ensure_args(t.path, env, args_env)
            op_s = '==' if t.op == 'eq' else '>='
            return f'len({avar}) {op_s} {t.length}'

        if isinstance(t, TypeTest):
            v = self._ensure_path(t.path, env, args_env)
            if t.exact:
                if len(t.types) == 1:
                    tsym = self._bindings.bind_type(t.types[0])
                    return f'type({v}) is {tsym}'
                rhs = self._bindings.bind_in(t.types)
                return f'type({v}) in {rhs}'
            if len(t.types) == 1:
                tsym = self._bindings.bind_type(t.types[0])
                return f'isinstance({v}, {tsym})'
            tsyms = ', '.join(self._bindings.bind_type(c) for c in t.types)
            return f'isinstance({v}, ({tsyms}))'

        if isinstance(t, ValTest):
            v = self._ensure_path(t.path, env, args_env)
            if t.op == 'is':
                rhs = self._bind_identity(t.value)
                return f'{v} is {rhs}'
            if t.op == 'eq':
                rhs = self._bindings.bind_value(t.value)
                return f'{v} == {rhs}'
            if t.op == 'in':
                rhs = self._bindings.bind_in(t.value)
                return f'{v} in {rhs}'
            raise ValueError(t.op)

        if isinstance(t, SameTest):
            va = self._ensure_path(t.path, env, args_env)
            vb = self._ensure_path(t.other, env, args_env)
            return f'{va} is {vb}'

        if isinstance(t, NotNoneTest):
            v = self._ensure_path(t.path, env, args_env)
            return f'{v} is not None'

        if isinstance(t, TraitTest):
            v = self._ensure_path(t.path, env, args_env)
            fn_sym = self._bindings.bind('fn', 'op_traits', op_traits)
            bits = list(t.trait)
            if not bits:
                return 'True'
            mask_expr = self._render_trait_mask(t.trait)
            if len(bits) == 1:
                return f'({fn_sym}(type({v})) & {mask_expr}) != 0'
            return f'({fn_sym}(type({v})) & {mask_expr}) == {mask_expr}'

        if isinstance(t, NotTest):
            inner = t.inner
            if isinstance(inner, ValTest):
                v = self._ensure_path(inner.path, env, args_env)
                if inner.op == 'is':
                    rhs = self._bind_identity(inner.value)
                    return f'{v} is not {rhs}'
                if inner.op == 'eq':
                    rhs = self._bindings.bind_value(inner.value)
                    return f'{v} != {rhs}'
                if inner.op == 'in':
                    rhs = self._bindings.bind_in(inner.value)
                    return f'{v} not in {rhs}'
            if isinstance(inner, TypeTest) and inner.exact:
                v = self._ensure_path(inner.path, env, args_env)
                if len(inner.types) == 1:
                    tsym = self._bindings.bind_type(inner.types[0])
                    return f'type({v}) is not {tsym}'
                rhs = self._bindings.bind_in(inner.types)
                return f'type({v}) not in {rhs}'
            if isinstance(inner, NotNoneTest):
                v = self._ensure_path(inner.path, env, args_env)
                return f'{v} is None'
            if isinstance(inner, SameTest):
                va = self._ensure_path(inner.path, env, args_env)
                vb = self._ensure_path(inner.other, env, args_env)
                return f'{va} is not {vb}'
            return f'not ({self._render_test(inner, env, args_env)})'

        if isinstance(t, PredTest):
            v = self._ensure_path(t.path, env, args_env)
            psym = self._bindings.bind('pred', t.name, t.fn)
            return f'{psym}({v})'

        raise TypeError(t)

    def _emit_node(
            self,
            node: DecisionNode,
            env: dict[Path, str],
            args_env: dict[Path, str],
    ) -> None:
        if isinstance(node, FailNode):
            return

        if isinstance(node, TryActionNode):
            rule = self._rules[node.rule_index]
            hsym = self._bindings.bind('h', rule.name, rule.handler)
            bound_vars = [self._ensure_path(p, env, args_env) for p in node.arg_paths]

            if rule.call_mode == 'direct':
                call_args = (['ctx', *bound_vars] if rule.pass_ctx else bound_vars)
            else:
                match_sym = self._bindings.bind('T', 'Match', Match)
                keys_sym = self._bindings.bind('K', rule.name, rule.param_vars)
                if len(bound_vars) == 0:
                    vals_expr = '()'
                elif len(bound_vars) == 1:
                    vals_expr = f'({bound_vars[0]},)'
                else:
                    vals_expr = '(' + ', '.join(bound_vars) + ')'
                m_expr = f'{match_sym}({keys_sym}, {vals_expr})'
                call_args = (['ctx', m_expr] if rule.pass_ctx else [m_expr])

            call_expr = f'{hsym}({", ".join(call_args)})'
            if self._trace:
                self._w.line(f'_trace_attempts[{node.rule_index}] += 1')

            has_ft = not isinstance(node.fallthrough, FailNode)
            if node.infallible and not has_ft:
                if self._trace:
                    self._w.line(f'_r = {call_expr}')
                    self._w.line(f'_trace_hits[{node.rule_index}] += 1')
                    self._w.line('return _r')
                else:
                    self._w.line(f'return {call_expr}')
            else:
                self._w.line(f'_r = {call_expr}')
                with self._w.block('if _r is not None:'):
                    if self._trace:
                        self._w.line(f'_trace_hits[{node.rule_index}] += 1')
                    self._w.line('return _r')
                if has_ft:
                    self._emit_node(node.fallthrough, env, args_env)
            return

        if isinstance(node, GuardNode):
            cond = self._render_test(node.test, env, args_env)
            with self._w.block(f'if {cond}:'):
                self._emit_node(node.body, dict(env), dict(args_env))
            self._emit_node(node.fallthrough, env, args_env)
            return

        if isinstance(node, SwitchNode):
            val_var = self._ensure_path(node.path, env, args_env)
            if node.kind == 'type_is':
                disc_var = self._fresh('tp')
                self._w.line(f'{disc_var} = type({val_var})')
            else:
                disc_var = val_var

            for bi, br in enumerate(node.branches):
                kw = 'if' if bi == 0 else 'elif'
                if node.kind == 'type_is':
                    rhs = self._bindings.bind_type(br.key)
                    header = f'{kw} {disc_var} is {rhs}:'
                elif node.kind == 'val_is':
                    rhs = self._bind_identity(br.key)
                    header = f'{kw} {disc_var} is {rhs}:'
                else:
                    rhs = self._bindings.bind_value(br.key)
                    header = f'{kw} {disc_var} == {rhs}:'

                with self._w.block(header):
                    self._emit_node(br.body, dict(env), dict(args_env))

            self._emit_node(node.fallthrough, env, args_env)
            return

        raise TypeError(node)

    def emit(self, root: DecisionNode) -> str:
        sig = '(ctx, op)' if self._pass_ctx else '(op)'
        with self._w.block(f'def {self._fn_name}{sig}:', allow_empty=True):
            env: dict[Path, str] = {ROOT_PATH: 'op'}
            args_env: dict[Path, str] = {}
            self._emit_node(root, env, args_env)
            lines = self._w.get_lines()
            if not lines or not lines[-1].startswith('    return '):
                self._w.line('return None')
        return self._w.render()


def _is_direct_passthrough(
        node: DecisionNode,
        rules: tuple[Rule[ta.Any, ta.Any], ...],
        *,
        trace: bool,
) -> Rule[ta.Any, ta.Any] | None:
    """
    When a root bucket has a single unconditional direct `(ctx, op)` rule (and tracing is off), dispatch directly
    to the rule's handler function with zero wrapper overhead.
    """

    if trace or not isinstance(node, TryActionNode):
        return None
    if not isinstance(node.fallthrough, FailNode):
        return None
    rule = rules[node.rule_index]
    if rule.call_mode != 'direct' or node.arg_paths != (ROOT_PATH,):
        return None
    return rule


def _key_hint(key: ta.Any) -> str:
    if isinstance(key, type):
        return key.__name__
    if isinstance(key, str):
        return key or 'empty'
    if isinstance(key, enum.Enum):
        return f'{type(key).__name__}_{key.name}'
    qn = getattr(key, '__qualname__', None)
    if isinstance(qn, str) and qn:
        return qn.replace('.', '_')
    name = getattr(key, '__name__', None)
    if isinstance(name, str) and name:
        return name
    return repr(key)


def _compute_fallback_fingerprint(
        name: str,
        dispatch_by: DispatchBy,
        trace: bool,
        rule_names: tuple[str, ...],
        module_source: str,
        bindings: tuple[ImportBinding, ...],
) -> str:
    h = hashlib.sha256()
    h.update(matcher_implementation_key().encode('utf-8'))
    h.update(b'\x00' + name.encode('utf-8'))
    h.update(b'\x00db=' + repr(dispatch_by).encode('utf-8'))
    h.update(b'\x00trace=' + (b'1' if trace else b'0'))
    for rn in rule_names:
        h.update(b'\x00r:' + rn.encode('utf-8'))
    for b in bindings:
        if b.expr is not None:
            ident = f'expr:{b.expr}'
        elif b.import_module and b.import_qualname:
            ident = f'{b.import_module}:{b.import_qualname}'
        else:
            ident = f'id:{id(b.value):#x}'
        h.update(b'\x00b:' + b.sym.encode('utf-8') + b'=' + ident.encode('utf-8'))
    h.update(b'\x00src\x00' + module_source.encode('utf-8'))
    return h.hexdigest()


def generate_source(
        tree: CompiledRuleTree,
        *,
        trace: bool = False,
        fingerprint: str | None = None,
) -> CompiledSource:
    """Generate clean, deterministic, pregen-ready Python source for `tree`."""

    bindings = BindingTable()
    pass_ctx = tree.rules[0].pass_ctx if tree.rules else True
    for r in tree.rules:
        if r.pass_ctx != pass_ctx:
            raise ValueError(f'RuleSet {tree.name!r} mixes pass_ctx=True and pass_ctx=False rules')

    root_specs: list[RootFunctionSpec] = []
    fn_sources: list[str] = []
    used_fn_names: set[str] = set()

    def _alloc_fn_name(hint: str) -> str:
        base = f'_match_{sanitize_ident(hint)}'
        cand = base
        idx = 1
        while cand in used_fn_names:
            cand = f'{base}_{idx}'
            idx += 1
        used_fn_names.add(cand)
        return cand

    for key, node in tree.root_trees:
        if tree.dispatch_by == 'type':
            key_expr = bindings.bind_type(key)
            hint = key.__name__
        else:
            hint = _key_hint(key)
            key_expr = bindings.bind_value(key, hint=hint)

        direct_rule = _is_direct_passthrough(node, tree.rules, trace=trace)
        if direct_rule is not None:
            hsym = bindings.bind('h', direct_rule.name, direct_rule.handler)
            root_specs.append(RootFunctionSpec(
                root_key=key,
                key_expr=key_expr,
                fn_name=hsym,
                source=None,
                direct_sym=hsym,
            ))
            continue

        fn_name = _alloc_fn_name(hint)
        emitter = _FnEmitter(fn_name, tree.rules, bindings, pass_ctx=pass_ctx, trace=trace)
        src = emitter.emit(node)
        root_specs.append(RootFunctionSpec(
            root_key=key,
            key_expr=key_expr,
            fn_name=fn_name,
            source=src,
        ))
        fn_sources.append(src)

    fb_name: str | None = None
    fb_src: str | None = None
    if tree.fallback_tree is not None and not isinstance(tree.fallback_tree, FailNode):
        fb_name = '_match_fallback'
        fb_emitter = _FnEmitter(fb_name, tree.rules, bindings, pass_ctx=pass_ctx, trace=trace)
        fb_src = fb_emitter.emit(tree.fallback_tree)
        fn_sources.append(fb_src)

    module_source = '\n\n\n'.join(fn_sources)
    rule_names = tuple(r.name for r in tree.rules)
    bound_entries = bindings.entries()
    fp = (
        fingerprint
        if fingerprint is not None
        else _compute_fallback_fingerprint(
            tree.name,
            tree.dispatch_by,
            trace,
            rule_names,
            module_source,
            bound_entries,
        )
    )

    return CompiledSource(
        name=tree.name,
        fingerprint=fp,
        trace=trace,
        rule_names=rule_names,
        root_specs=tuple(root_specs),
        bindings=bound_entries,
        fallback_fn_name=fb_name,
        fallback_source=fb_src,
        module_source=module_source,
        dispatch_by=tree.dispatch_by,
    )
