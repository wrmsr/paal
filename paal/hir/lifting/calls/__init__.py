"""
Call lifting subpackage (`CallRules`, declarative `PureCSpec` table, `StructCallRules`, and compiled builtin matchers).
"""
from .builtinops import BuiltinOpEmitters as BuiltinOpEmitters
from .builtinops import ensure_abc_setup as _ensure_abc_setup
from .builtinops import ensure_abc_setup as ensure_abc_setup
from .builtinrules import default_builtin_plain_matcher as default_builtin_plain_matcher
from .builtinrules import default_builtin_plain_rules as default_builtin_plain_rules
from .methodrules import BuiltinCallSite as BuiltinCallSite
from .methodrules import default_builtin_method_matcher as default_builtin_method_matcher
from .methodrules import default_builtin_method_rules as default_builtin_method_rules
from .purec import BOUND_PURE_C_SPECS as BOUND_PURE_C_SPECS
from .purec import PURE_C_SPECS as PURE_C_SPECS
from .purec import PureCSpec as PureCSpec
from .purec import is_truthy_or_none as is_truthy_or_none
from .purec import pure_c_info as _pure_c_info
from .purec import pure_c_info as pure_c_info
from .rules import BUILTIN_KINDS as BUILTIN_KINDS
from .rules import CallRules as CallRules
from .structcalls import StructCallRules as StructCallRules
