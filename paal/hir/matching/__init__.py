# flake8: noqa: E402
"""Typed declarative pattern matching, decision-tree compilation, AOT codegen, and composable rule sets for HIR."""
from ...utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)


##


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
from .runtime import sibling_aot_module_name as sibling_aot_module_name
from .tree import CompiledRuleTree as CompiledRuleTree
from .tree import DecisionNode as DecisionNode
from .tree import FailNode as FailNode
from .tree import GuardNode as GuardNode
from .tree import SwitchBranch as SwitchBranch
from .tree import SwitchNode as SwitchNode
from .tree import TryActionNode as TryActionNode
from .tree import compile_ruleset as compile_ruleset
