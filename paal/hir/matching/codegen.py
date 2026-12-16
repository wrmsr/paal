"""
Standalone, AOT-ready Python source code generator for `CompiledRuleTree`.

Generates small, flat, JIT-friendly per-root-Op Python functions (`def _match_<OpName>(ctx, op): ...`) using exact
`type(x) is _T_Cls` checks, hoisted path locals, `SwitchNode` `if`/`elif` chains, direct positional calls for Layer 2C
rules, and zero-dict `Match` construction for Layer 2B rules. Completely self-contained (shares zero machinery with
`paal.utils.dataclasses`).
"""
import enum
import hashlib
import math
import re
import typing as ta

from ...utils import check
from ...utils import dataclasses as dc
from .patterns import Match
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
from .tree import Path
from .tree import PredTest
from .tree import SameTest
from .tree import SwitchNode
from .tree import Test
from .tree import TryActionNode
from .tree import TypeTest
from .tree import ValTest


##


_IDENT_RE = re.compile(r'[^0-9A-Za-z_]')


def _sanitize_ident(raw: str) -> str:
    s = _IDENT_RE.sub('_', raw)
    if not s or s[0].isdigit():
        s = '_' + s
    return s


@dc.dataclass(frozen=True, slots=True)
class BindingEntry:
    """An external runtime object referenced by a generated matcher module."""

    sym: str
    value: ta.Any
    import_module: str | None = None
    import_qualname: str | None = None


@dc.dataclass(frozen=True, slots=True)
class RootFunctionSpec:
    """Dispatch specification for one exact root class."""

    root_cls: type
    fn_name: str
    source: str | None  # None when dispatching directly to a bound rule handler symbol
    direct_sym: str | None = None


@dc.dataclass(frozen=True, slots=True)
class CompiledSource:
    """
    Deterministic generated Python source + symbol manifest for a compiled `RuleSet`.

    Can be executed dynamically at boot (`runtime.py`) or rendered to a standalone `.py` file via
    `render_aot_module()` for build-time AOT compilation.
    """

    name: str
    fingerprint: str
    trace: bool
    rule_names: tuple[str, ...]
    root_specs: tuple[RootFunctionSpec, ...]
    bindings: tuple[BindingEntry, ...]
    fallback_fn_name: str | None
    fallback_source: str | None
    module_source: str

    def render_aot_module(self) -> str:
        """
        Render a standalone importable Python module for future build-time AOT codegen.

        Raises `ValueError` if any bound handler, type, or value is a non-importable local object/lambda.
        """

        lines: list[str] = [
            '# @omlish-generated',
            f'"""Prebuilt compiled matcher for {self.name!r} (fingerprint={self.fingerprint[:16]})."""',
            'import typing as ta',
            '',
        ]

        import_lines: list[str] = []
        alias_lines: list[str] = []
        for b in self.bindings:
            if b.import_module is None or b.import_qualname is None or '<locals>' in b.import_qualname:
                raise ValueError(
                    f'Cannot render AOT module for {self.name!r}: binding {b.sym!r} ({b.value!r}) is not '
                    f'top-level importable',
                )
            top = b.import_qualname.split('.', 1)[0]
            if '.' not in b.import_qualname:
                import_lines.append(f'from {b.import_module} import {top} as {b.sym}')
            else:
                mod_alias = f'_mod_{_sanitize_ident(b.import_module)}'
                imp_stmt = f'import {b.import_module} as {mod_alias}'
                if imp_stmt not in import_lines:
                    import_lines.append(imp_stmt)
                alias_lines.append(f'{b.sym} = {mod_alias}.{b.import_qualname}')

        lines.extend(sorted(set(import_lines)))
        if alias_lines:
            lines.append('')
            lines.extend(alias_lines)

        lines.extend([
            '',
            '',
            '##',
            '',
            '',
            f'FINGERPRINT: str = {self.fingerprint!r}',
            f'RULE_NAMES: tuple[str, ...] = {self.rule_names!r}',
            '',
            self.module_source,
            '',
            'DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({',
        ])
        for spec in self.root_specs:
            cls_sym = next(b.sym for b in self.bindings if b.value is spec.root_cls)
            target = spec.direct_sym if spec.direct_sym is not None else spec.fn_name
            lines.append(f'    {cls_sym}: {target},')
        lines.append('})')
        lines.append(f'FALLBACK = {self.fallback_fn_name or "None"}')
        lines.append('')
        return '\n'.join(lines)


# Internal binding table & emitter


def _import_info(obj: ta.Any) -> tuple[str | None, str | None]:
    if isinstance(obj, enum.Enum):
        cls = type(obj)
        mod = getattr(cls, '__module__', None)
        qn = getattr(cls, '__qualname__', None)
        if mod and qn and '<locals>' not in qn:
            return mod, f'{qn}.{obj.name}'
        return None, None
    mod = getattr(obj, '__module__', None)
    qn = getattr(obj, '__qualname__', None)
    if mod and qn and '<locals>' not in qn:
        return mod, qn
    return None, None


def _inline_literal(val: ta.Any) -> str | None:
    if val is None:
        return 'None'
    if val is True:
        return 'True'
    if val is False:
        return 'False'
    tp = type(val)
    if tp is int:
        return repr(val)
    if tp is str:
        return repr(val)
    if tp is bytes:
        return repr(val)
    if tp is float and math.isfinite(val):
        return repr(val)
    return None


class _Bindings:
    def __init__(self) -> None:
        super().__init__()

        self._by_id: dict[tuple[str, int], str] = {}
        self._entries: list[BindingEntry] = []
        self._used_syms: set[str] = set()

    def _alloc_sym(self, prefix: str, hint: str) -> str:
        base = f'_{prefix}_{_sanitize_ident(hint)}'
        sym = base
        idx = 1
        while sym in self._used_syms:
            sym = f'{base}_{idx}'
            idx += 1
        self._used_syms.add(sym)
        return sym

    def bind(self, prefix: str, hint: str, value: ta.Any) -> str:
        key = (prefix, id(value))
        existing = self._by_id.get(key)
        if existing is not None:
            return existing
        sym = self._alloc_sym(prefix, hint)
        mod, qn = _import_info(value)
        self._entries.append(BindingEntry(sym=sym, value=value, import_module=mod, import_qualname=qn))
        self._by_id[key] = sym
        return sym

    def bind_type(self, cls: type) -> str:
        return self.bind('T', cls.__name__, cls)

    def bind_value(self, val: ta.Any, hint: str = 'val') -> str:
        lit = _inline_literal(val)
        if lit is not None:
            return lit
        if isinstance(val, type):
            return self.bind_type(val)
        if isinstance(val, enum.Enum):
            return self.bind('E', f'{type(val).__name__}_{val.name}', val)
        return self.bind('C', hint, val)

    def bind_in_tuple(self, vals: tuple[ta.Any, ...]) -> str:
        parts = [self.bind_value(v) for v in vals]
        if len(parts) == 1:
            return f'({parts[0]},)'
        return '(' + ', '.join(parts) + ')'

    def entries(self) -> tuple[BindingEntry, ...]:
        return tuple(self._entries)


class _FnEmitter:
    """Emits one flat Python matcher function from a `DecisionNode`."""

    def __init__(
            self,
            fn_name: str,
            rules: tuple[Rule[ta.Any, ta.Any], ...],
            bindings: _Bindings,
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
        self._lines: list[str] = []

    def _fresh(self, prefix: str = 'v') -> str:
        name = f'_{prefix}{self._tmp_idx}'
        self._tmp_idx += 1
        return name

    def _emit_line(self, indent: int, text: str) -> None:
        self._lines.append(('    ' * indent) + text)

    def _ensure_args(
            self,
            path: Path,
            indent: int,
            env: dict[Path, str],
            args_env: dict[Path, str],
    ) -> str:
        existing = args_env.get(path)
        if existing is not None:
            return existing
        base_var = self._ensure_path(path, indent, env, args_env)
        avar = self._fresh('args')
        self._emit_line(indent, f'{avar} = {base_var}.args')
        args_env[path] = avar
        return avar

    def _ensure_path(
            self,
            path: Path,
            indent: int,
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
            avar = self._ensure_args(parent, indent, env, args_env)
            var_name = self._fresh('a')
            self._emit_line(indent, f'{var_name} = {avar}[{step.index}]')
            env[path] = var_name
            return var_name
        if isinstance(step, AttrStep):
            pvar = self._ensure_path(parent, indent, env, args_env)
            var_name = self._fresh('f')
            self._emit_line(indent, f'{var_name} = {pvar}.{step.name}')
            env[path] = var_name
            return var_name
        if isinstance(step, ExtractStep):
            pvar = self._ensure_path(parent, indent, env, args_env)
            ext = step.extractor
            ext_sym = self._bindings.bind('ext', ext.name, ext.fn)
            var_name = self._fresh('e')
            if ext.identity_unless_type is not None:
                tsym = self._bindings.bind_type(ext.identity_unless_type)
                self._emit_line(indent, f'{var_name} = {ext_sym}({pvar}) if type({pvar}) is {tsym} else {pvar}')
            else:
                self._emit_line(indent, f'{var_name} = {ext_sym}({pvar})')
            env[path] = var_name
            return var_name
        raise TypeError(step)

    def _render_test(
            self,
            t: Test,
            indent: int,
            env: dict[Path, str],
            args_env: dict[Path, str],
    ) -> str:
        if isinstance(t, LenTest):
            avar = self._ensure_args(t.path, indent, env, args_env)
            op_s = '==' if t.op == 'eq' else '>='
            return f'len({avar}) {op_s} {t.length}'

        if isinstance(t, TypeTest):
            v = self._ensure_path(t.path, indent, env, args_env)
            if t.exact:
                if len(t.types) == 1:
                    tsym = self._bindings.bind_type(t.types[0])
                    return f'type({v}) is {tsym}'
                tsyms = ', '.join(self._bindings.bind_type(c) for c in t.types)
                return f'type({v}) in ({tsyms})'
            if len(t.types) == 1:
                tsym = self._bindings.bind_type(t.types[0])
                return f'isinstance({v}, {tsym})'
            tsyms = ', '.join(self._bindings.bind_type(c) for c in t.types)
            return f'isinstance({v}, ({tsyms}))'

        if isinstance(t, ValTest):
            v = self._ensure_path(t.path, indent, env, args_env)
            if t.op == 'is':
                rhs = self._bindings.bind_value(t.value)
                return f'{v} is {rhs}'
            if t.op == 'eq':
                rhs = self._bindings.bind_value(t.value)
                return f'{v} == {rhs}'
            if t.op == 'in':
                rhs = self._bindings.bind_in_tuple(t.value)
                return f'{v} in {rhs}'
            raise ValueError(t.op)

        if isinstance(t, SameTest):
            va = self._ensure_path(t.path, indent, env, args_env)
            vb = self._ensure_path(t.other, indent, env, args_env)
            return f'{va} is {vb}'

        if isinstance(t, NotNoneTest):
            v = self._ensure_path(t.path, indent, env, args_env)
            return f'{v} is not None'

        if isinstance(t, PredTest):
            v = self._ensure_path(t.path, indent, env, args_env)
            psym = self._bindings.bind('pred', t.name, t.fn)
            return f'{psym}({v})'

        raise TypeError(t)

    def _emit_node(
            self,
            node: DecisionNode,
            indent: int,
            env: dict[Path, str],
            args_env: dict[Path, str],
    ) -> None:
        if isinstance(node, FailNode):
            return

        if isinstance(node, TryActionNode):
            rule = self._rules[node.rule_index]
            hsym = self._bindings.bind('h', rule.name, rule.handler)
            bound_vars = [self._ensure_path(p, indent, env, args_env) for p in node.arg_paths]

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
                self._emit_line(indent, f'_trace_attempts[{node.rule_index}] += 1')

            has_ft = not isinstance(node.fallthrough, FailNode)
            if node.infallible and not has_ft:
                if self._trace:
                    self._emit_line(indent, f'_r = {call_expr}')
                    self._emit_line(indent, f'_trace_hits[{node.rule_index}] += 1')
                    self._emit_line(indent, 'return _r')
                else:
                    self._emit_line(indent, f'return {call_expr}')
            else:
                self._emit_line(indent, f'_r = {call_expr}')
                self._emit_line(indent, 'if _r is not None:')
                if self._trace:
                    self._emit_line(indent + 1, f'_trace_hits[{node.rule_index}] += 1')
                self._emit_line(indent + 1, 'return _r')
                if has_ft:
                    self._emit_node(node.fallthrough, indent, env, args_env)
            return

        if isinstance(node, GuardNode):
            cond = self._render_test(node.test, indent, env, args_env)
            self._emit_line(indent, f'if {cond}:')
            body_start = len(self._lines)
            self._emit_node(node.body, indent + 1, dict(env), dict(args_env))
            if len(self._lines) == body_start:
                self._emit_line(indent + 1, 'pass')
            self._emit_node(node.fallthrough, indent, env, args_env)
            return

        if isinstance(node, SwitchNode):
            val_var = self._ensure_path(node.path, indent, env, args_env)
            if node.kind == 'type_is':
                disc_var = self._fresh('tp')
                self._emit_line(indent, f'{disc_var} = type({val_var})')
            else:
                disc_var = val_var

            for bi, br in enumerate(node.branches):
                kw = 'if' if bi == 0 else 'elif'
                if node.kind == 'type_is':
                    rhs = self._bindings.bind_type(br.key)
                    self._emit_line(indent, f'{kw} {disc_var} is {rhs}:')
                elif node.kind == 'val_is':
                    rhs = self._bindings.bind_value(br.key)
                    self._emit_line(indent, f'{kw} {disc_var} is {rhs}:')
                else:
                    rhs = self._bindings.bind_value(br.key)
                    self._emit_line(indent, f'{kw} {disc_var} == {rhs}:')

                b_start = len(self._lines)
                self._emit_node(br.body, indent + 1, dict(env), dict(args_env))
                if len(self._lines) == b_start:
                    self._emit_line(indent + 1, 'pass')

            self._emit_node(node.fallthrough, indent, env, args_env)
            return

        raise TypeError(node)

    def emit(self, root: DecisionNode) -> str:
        sig = '(ctx, op)' if self._pass_ctx else '(op)'
        self._emit_line(0, f'def {self._fn_name}{sig}:')
        env: dict[Path, str] = {ROOT_PATH: 'op'}
        args_env: dict[Path, str] = {}
        self._emit_node(root, 1, env, args_env)
        # Emit trailing `return None` unless the last emitted top-level body statement already returned unconditionally.
        if not self._lines or not self._lines[-1].startswith('    return '):
            self._emit_line(1, 'return None')
        return '\n'.join(self._lines)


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


def _compute_fingerprint(
        name: str,
        trace: bool,
        rule_names: tuple[str, ...],
        module_source: str,
        bindings: tuple[BindingEntry, ...],
) -> str:
    h = hashlib.sha256()
    h.update(name.encode('utf-8'))
    h.update(b'\x00trace=' + (b'1' if trace else b'0'))
    for rn in rule_names:
        h.update(b'\x00r:' + rn.encode('utf-8'))
    for b in bindings:
        ident = (
            f'{b.import_module}:{b.import_qualname}'
            if (b.import_module and b.import_qualname)
            else f'id:{id(b.value):#x}'
        )
        h.update(b'\x00b:' + b.sym.encode('utf-8') + b'=' + ident.encode('utf-8'))
    h.update(b'\x00src\x00' + module_source.encode('utf-8'))
    return h.hexdigest()


def generate_source(
        tree: CompiledRuleTree,
        *,
        trace: bool = False,
) -> CompiledSource:
    """Generate clean, deterministic, AOT-ready Python source for `tree`."""

    bindings = _Bindings()
    pass_ctx = tree.rules[0].pass_ctx if tree.rules else True
    for r in tree.rules:
        if r.pass_ctx != pass_ctx:
            raise ValueError(f'RuleSet {tree.name!r} mixes pass_ctx=True and pass_ctx=False rules')

    root_specs: list[RootFunctionSpec] = []
    fn_sources: list[str] = []

    for cls, node in tree.root_trees:
        # Always bind root class so AOT module rendering has the class symbol available.
        bindings.bind_type(cls)
        direct_rule = _is_direct_passthrough(node, tree.rules, trace=trace)
        if direct_rule is not None:
            hsym = bindings.bind('h', direct_rule.name, direct_rule.handler)
            root_specs.append(RootFunctionSpec(
                root_cls=cls,
                fn_name=hsym,
                source=None,
                direct_sym=hsym,
            ))
            continue

        fn_name = f'_match_{_sanitize_ident(cls.__name__)}'
        emitter = _FnEmitter(fn_name, tree.rules, bindings, pass_ctx=pass_ctx, trace=trace)
        src = emitter.emit(node)
        root_specs.append(RootFunctionSpec(root_cls=cls, fn_name=fn_name, source=src))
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
    fp = _compute_fingerprint(tree.name, trace, rule_names, module_source, bound_entries)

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
    )
