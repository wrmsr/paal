# flake8: noqa: E402
"""Typed declarative pattern matching, decision-tree compilation, code pregen, and composable rule sets for HIR."""
import importlib
import typing as ta

from ...utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)


##


if ta.TYPE_CHECKING:
    from .codegen import (
        BindingEntry,
        CompiledSource,
        RootFunctionSpec,
        generate_source,
    )

    from .fusions import (
        FusionContext,
        FusionRule,
        FusionRuleSet,
        GraphUseScan,
        UseIndex,
        find_sole_kill_index,
        is_single_kill_op,
        remove_ops_in_order,
        rewound_state,
        run_fusions,
        scan_graph_uses,
        scrub_drops_in_range,
        state_mentions_non_drop,
    )

    from .keys import (
        MATCHER_FORMAT_VERSION,
        matcher_implementation_key,
        ruleset_key,
    )

    from .patterns import (
        IS_NONE,
        IS_NOT_NONE,
        STRIP_DUP,
        AndPat,
        AnyPat,
        AttrEq,
        AttrIn,
        AttrIs,
        AttrIsNot,
        AttrNotEq,
        AttrNotIn,
        AttrPat,
        ConstOf,
        ConstPat,
        Extractor,
        ExtractPat,
        HasTrait,
        InPat,
        IsNoneMarker,
        IsNotNoneMarker,
        Match,
        NotNonePat,
        NotPat,
        ObjIs,
        OpPat,
        OrPat,
        Pat,
        Pred,
        PredPat,
        RepIs,
        TraitPat,
        TypePat,
        ValEq,
        ValIn,
        Var,
        and_pat,
        any_pat,
        attr_pat,
        eq_pat,
        extract_pat,
        has_trait_pat,
        in_pat,
        is_none_pat,
        is_pat,
        not_none_pat,
        not_pat,
        op_pat,
        or_pat,
        pred_pat,
        strip_dup,
        var,
    )

    from .rules import (
        DispatchBy,
        Rule,
        RuleBuilder,
        RuleSet,
        normalize_dispatch_by,
    )

    from .runtime import (
        CompiledMatcher,
        MatcherDefinition,
        MatcherStats,
        ModulePrebuiltLoader,
        PrebuiltLoader,
        RuleStat,
        compile_matcher,
        define_matcher,
        sibling_pregen_module_name,
    )

    from .tree import (
        CompiledRuleTree,
        DecisionNode,
        FailNode,
        GuardNode,
        SwitchBranch,
        SwitchNode,
        TryActionNode,
        compile_ruleset,
    )


_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    'BindingEntry': ('.codegen', 'BindingEntry'),
    'CompiledSource': ('.codegen', 'CompiledSource'),
    'RootFunctionSpec': ('.codegen', 'RootFunctionSpec'),
    'generate_source': ('.codegen', 'generate_source'),
    'FusionContext': ('.fusions', 'FusionContext'),
    'FusionRule': ('.fusions', 'FusionRule'),
    'FusionRuleSet': ('.fusions', 'FusionRuleSet'),
    'GraphUseScan': ('.fusions', 'GraphUseScan'),
    'UseIndex': ('.fusions', 'UseIndex'),
    'find_sole_kill_index': ('.fusions', 'find_sole_kill_index'),
    'is_single_kill_op': ('.fusions', 'is_single_kill_op'),
    'remove_ops_in_order': ('.fusions', 'remove_ops_in_order'),
    'rewound_state': ('.fusions', 'rewound_state'),
    'run_fusions': ('.fusions', 'run_fusions'),
    'scan_graph_uses': ('.fusions', 'scan_graph_uses'),
    'scrub_drops_in_range': ('.fusions', 'scrub_drops_in_range'),
    'state_mentions_non_drop': ('.fusions', 'state_mentions_non_drop'),
    'MATCHER_FORMAT_VERSION': ('.keys', 'MATCHER_FORMAT_VERSION'),
    'matcher_implementation_key': ('.keys', 'matcher_implementation_key'),
    'ruleset_key': ('.keys', 'ruleset_key'),
    'IS_NONE': ('.patterns', 'IS_NONE'),
    'IS_NOT_NONE': ('.patterns', 'IS_NOT_NONE'),
    'STRIP_DUP': ('.patterns', 'STRIP_DUP'),
    'AndPat': ('.patterns', 'AndPat'),
    'AnyPat': ('.patterns', 'AnyPat'),
    'AttrEq': ('.patterns', 'AttrEq'),
    'AttrIn': ('.patterns', 'AttrIn'),
    'AttrIs': ('.patterns', 'AttrIs'),
    'AttrIsNot': ('.patterns', 'AttrIsNot'),
    'AttrNotEq': ('.patterns', 'AttrNotEq'),
    'AttrNotIn': ('.patterns', 'AttrNotIn'),
    'AttrPat': ('.patterns', 'AttrPat'),
    'ConstOf': ('.patterns', 'ConstOf'),
    'ConstPat': ('.patterns', 'ConstPat'),
    'Extractor': ('.patterns', 'Extractor'),
    'ExtractPat': ('.patterns', 'ExtractPat'),
    'HasTrait': ('.patterns', 'HasTrait'),
    'InPat': ('.patterns', 'InPat'),
    'IsNoneMarker': ('.patterns', 'IsNoneMarker'),
    'IsNotNoneMarker': ('.patterns', 'IsNotNoneMarker'),
    'Match': ('.patterns', 'Match'),
    'NotNonePat': ('.patterns', 'NotNonePat'),
    'NotPat': ('.patterns', 'NotPat'),
    'ObjIs': ('.patterns', 'ObjIs'),
    'OpPat': ('.patterns', 'OpPat'),
    'OrPat': ('.patterns', 'OrPat'),
    'Pat': ('.patterns', 'Pat'),
    'Pred': ('.patterns', 'Pred'),
    'PredPat': ('.patterns', 'PredPat'),
    'RepIs': ('.patterns', 'RepIs'),
    'TraitPat': ('.patterns', 'TraitPat'),
    'TypePat': ('.patterns', 'TypePat'),
    'ValEq': ('.patterns', 'ValEq'),
    'ValIn': ('.patterns', 'ValIn'),
    'Var': ('.patterns', 'Var'),
    'and_pat': ('.patterns', 'and_pat'),
    'any_pat': ('.patterns', 'any_pat'),
    'attr_pat': ('.patterns', 'attr_pat'),
    'eq_pat': ('.patterns', 'eq_pat'),
    'extract_pat': ('.patterns', 'extract_pat'),
    'has_trait_pat': ('.patterns', 'has_trait_pat'),
    'in_pat': ('.patterns', 'in_pat'),
    'is_none_pat': ('.patterns', 'is_none_pat'),
    'is_pat': ('.patterns', 'is_pat'),
    'not_none_pat': ('.patterns', 'not_none_pat'),
    'not_pat': ('.patterns', 'not_pat'),
    'op_pat': ('.patterns', 'op_pat'),
    'or_pat': ('.patterns', 'or_pat'),
    'pred_pat': ('.patterns', 'pred_pat'),
    'strip_dup': ('.patterns', 'strip_dup'),
    'var': ('.patterns', 'var'),
    'DispatchBy': ('.rules', 'DispatchBy'),
    'Rule': ('.rules', 'Rule'),
    'RuleBuilder': ('.rules', 'RuleBuilder'),
    'RuleSet': ('.rules', 'RuleSet'),
    'normalize_dispatch_by': ('.rules', 'normalize_dispatch_by'),
    'CompiledMatcher': ('.runtime', 'CompiledMatcher'),
    'MatcherDefinition': ('.runtime', 'MatcherDefinition'),
    'MatcherStats': ('.runtime', 'MatcherStats'),
    'ModulePrebuiltLoader': ('.runtime', 'ModulePrebuiltLoader'),
    'PrebuiltLoader': ('.runtime', 'PrebuiltLoader'),
    'RuleStat': ('.runtime', 'RuleStat'),
    'compile_matcher': ('.runtime', 'compile_matcher'),
    'define_matcher': ('.runtime', 'define_matcher'),
    'sibling_pregen_module_name': ('.runtime', 'sibling_pregen_module_name'),
    'CompiledRuleTree': ('.tree', 'CompiledRuleTree'),
    'DecisionNode': ('.tree', 'DecisionNode'),
    'FailNode': ('.tree', 'FailNode'),
    'GuardNode': ('.tree', 'GuardNode'),
    'SwitchBranch': ('.tree', 'SwitchBranch'),
    'SwitchNode': ('.tree', 'SwitchNode'),
    'TryActionNode': ('.tree', 'TryActionNode'),
    'compile_ruleset': ('.tree', 'compile_ruleset'),
}


def __getattr__(name: str) -> ta.Any:
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
    mod_name, attr_name = target
    mod = importlib.import_module(mod_name, __name__)
    val = getattr(mod, attr_name)
    globals()[name] = val
    return val


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_LAZY_EXPORTS))
