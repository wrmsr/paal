"""
Call lifting subpackage (`CallRules`, declarative `PureCSpec` table, `StructCallRules`, and compiled builtin matchers).
"""
from .builtinops import (
    BuiltinOpEmitters,
    ensure_abc_setup,
    ensure_abc_setup as _ensure_abc_setup,
)

from .builtinrules import (
    default_builtin_plain_matcher,
    default_builtin_plain_rules,
)

from .methodrules import (
    BuiltinCallSite,
    default_builtin_method_matcher,
    default_builtin_method_rules,
)

from .purec import (
    BOUND_PURE_C_SPECS,
    PURE_C_SPECS,
    PureCSpec,
    is_truthy_or_none,
    pure_c_info,
    pure_c_info as _pure_c_info,
)

from .rules import (
    BUILTIN_KINDS,
    CallRules,
)

from .structcalls import (
    StructCallRules,
)
