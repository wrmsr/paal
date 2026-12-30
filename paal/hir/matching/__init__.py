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
    from .codegen import BindingEntry as BindingEntry
    from .codegen import CompiledSource as CompiledSource
    from .codegen import RootFunctionSpec as RootFunctionSpec
    from .codegen import generate_source as generate_source
    from .fusions import FusionContext as FusionContext
    from .fusions import FusionRule as FusionRule
    from .fusions import FusionRuleSet as FusionRuleSet
    from .fusions import GraphUseScan as GraphUseScan
    from .fusions import UseIndex as UseIndex
    from .fusions import find_sole_kill_index as find_sole_kill_index
    from .fusions import is_single_kill_op as is_single_kill_op
    from .fusions import remove_ops_in_order as remove_ops_in_order
    from .fusions import rewound_state as rewound_state
    from .fusions import run_fusions as run_fusions
    from .fusions import scan_graph_uses as scan_graph_uses
    from .fusions import scrub_drops_in_range as scrub_drops_in_range
    from .fusions import state_mentions_non_drop as state_mentions_non_drop
    from .keys import MATCHER_FORMAT_VERSION as MATCHER_FORMAT_VERSION
    from .keys import matcher_implementation_key as matcher_implementation_key
    from .keys import ruleset_key as ruleset_key
    from .patterns import IS_NONE as IS_NONE
    from .patterns import IS_NOT_NONE as IS_NOT_NONE
    from .patterns import STRIP_DUP as STRIP_DUP
    from .patterns import AndPat as AndPat
    from .patterns import AnyPat as AnyPat
    from .patterns import AttrEq as AttrEq
    from .patterns import AttrIn as AttrIn
    from .patterns import AttrIs as AttrIs
    from .patterns import AttrIsNot as AttrIsNot
    from .patterns import AttrNotEq as AttrNotEq
    from .patterns import AttrNotIn as AttrNotIn
    from .patterns import AttrPat as AttrPat
    from .patterns import ConstOf as ConstOf
    from .patterns import ConstPat as ConstPat
    from .patterns import Extractor as Extractor
    from .patterns import ExtractPat as ExtractPat
    from .patterns import HasTrait as HasTrait
    from .patterns import InPat as InPat
    from .patterns import IsNoneMarker as IsNoneMarker
    from .patterns import IsNotNoneMarker as IsNotNoneMarker
    from .patterns import Match as Match
    from .patterns import NotNonePat as NotNonePat
    from .patterns import NotPat as NotPat
    from .patterns import ObjIs as ObjIs
    from .patterns import OpPat as OpPat
    from .patterns import OrPat as OrPat
    from .patterns import Pat as Pat
    from .patterns import Pred as Pred
    from .patterns import PredPat as PredPat
    from .patterns import RepIs as RepIs
    from .patterns import TraitPat as TraitPat
    from .patterns import TypePat as TypePat
    from .patterns import ValEq as ValEq
    from .patterns import ValIn as ValIn
    from .patterns import Var as Var
    from .patterns import and_pat as and_pat
    from .patterns import any_pat as any_pat
    from .patterns import attr_pat as attr_pat
    from .patterns import eq_pat as eq_pat
    from .patterns import extract_pat as extract_pat
    from .patterns import has_trait_pat as has_trait_pat
    from .patterns import in_pat as in_pat
    from .patterns import is_none_pat as is_none_pat
    from .patterns import is_pat as is_pat
    from .patterns import not_none_pat as not_none_pat
    from .patterns import not_pat as not_pat
    from .patterns import op_pat as op_pat
    from .patterns import or_pat as or_pat
    from .patterns import pred_pat as pred_pat
    from .patterns import strip_dup as strip_dup
    from .patterns import var as var
    from .rules import DispatchBy as DispatchBy
    from .rules import Rule as Rule
    from .rules import RuleBuilder as RuleBuilder
    from .rules import RuleSet as RuleSet
    from .rules import normalize_dispatch_by as normalize_dispatch_by
    from .runtime import CompiledMatcher as CompiledMatcher
    from .runtime import MatcherDefinition as MatcherDefinition
    from .runtime import MatcherStats as MatcherStats
    from .runtime import ModulePrebuiltLoader as ModulePrebuiltLoader
    from .runtime import PrebuiltLoader as PrebuiltLoader
    from .runtime import RuleStat as RuleStat
    from .runtime import compile_matcher as compile_matcher
    from .runtime import define_matcher as define_matcher
    from .runtime import sibling_pregen_module_name as sibling_pregen_module_name
    from .tree import CompiledRuleTree as CompiledRuleTree
    from .tree import DecisionNode as DecisionNode
    from .tree import FailNode as FailNode
    from .tree import GuardNode as GuardNode
    from .tree import SwitchBranch as SwitchBranch
    from .tree import SwitchNode as SwitchNode
    from .tree import TryActionNode as TryActionNode
    from .tree import compile_ruleset as compile_ruleset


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
