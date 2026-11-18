"""
The operator sites whose recorded operand types have a fast path: arithmetic and compares of ints and of
floats, subscripts of a list or a tuple by an int, truth tests.

Planned from what the first tier recorded (paal.feedback), for any engine: each plan says what a guarded fast path
at one instruction may assume, and nothing about how an engine lowers it.
"""


from ..bytecode.decoding import DecodedCode
from ..feedback import FeedbackBuffer


##


# NB_ operator codes (BINARY_OP's oparg) with an inline compact-int fast path -> the machine-op mnemonic used on the
# unboxed values. Arithmetic-only, and only ops that cannot overflow when both operands are compact (< 2**30 in
# magnitude, so add/sub < 2**31 and mul < 2**60, within a 63-bit Py_ssize_t). NB_ADD=0, NB_MULTIPLY=5, NB_SUBTRACT=10.
# The in-place forms (NB_INPLACE_ADD=13, NB_INPLACE_MULTIPLY=18, NB_INPLACE_SUBTRACT=23 - `t += x`) share them: the
# fast path has guarded both operands to be exactly int (or float), which define no __iadd__ & co., so in-place falls
# back to the plain operator - CPython's own specializer maps them to the same BINARY_OP_ADD_INT etc.
_INT_BINOP_OPS: dict[int, str] = {
    0: 'add',
    5: 'mul',
    10: 'sub',
    13: 'add',
    18: 'mul',
    23: 'sub',
}


# float shares the arithmetic op set; the fast path unboxes ob_fval (no compact concept) and reboxes PyFloat_FromDouble.
# Floats also divide - a zero divisor misses, for the interpreter to raise - and power, through float_pow's plain case
# (paal_float_pow, docs/48).
_FLOAT_BINOP_OPS: dict[int, str] = {**_INT_BINOP_OPS, 11: 'div', 24: 'div', 8: 'pow', 21: 'pow'}


# COMPARE_OP's rich-compare code (oparg >> 5) -> the signed 64-bit machine-compare mnemonic on the unboxed values.
# Py_LT=0, Py_LE=1, Py_EQ=2, Py_NE=3, Py_GT=4, Py_GE=5.
_INT_CMP_OPS: dict[int, str] = {0: 'csltl', 1: 'cslel', 2: 'ceql', 3: 'cnel', 4: 'csgtl', 5: 'csgel'}


# ... and the IEEE compare on the unboxed doubles (CPython's COMPARE_OP_FLOAT, docs/48): ordered for <, <=, >, >=, ==
# (false against a NaN), unordered-or-unequal for != (true against a NaN) - Python's float comparisons exactly.
_FLOAT_CMP_OPS: dict[int, str] = {0: 'cltd', 1: 'cled', 2: 'ceqd', 3: 'cned', 4: 'cgtd', 5: 'cged'}


# BINARY_OP's oparg for `[]` (3.14 compiles subscripts as a binary op) and the (container, index) types specialized
_NB_SUBSCR = 26


_SUBSCR_KINDS: dict[tuple[type, type], str] = {
    (list, int): 'sub:list_int',
    (tuple, int): 'sub:tuple_int',
}


_TO_BOOL_KINDS: dict[type, str] = {
    bool: 'tobool:bool',
    int: 'tobool:int',
    type(None): 'tobool:none',
    str: 'tobool:str',
    list: 'tobool:list',
}


def plan_specialization(decoded: DecodedCode, fb: FeedbackBuffer) -> tuple[dict[int, str], dict[int, int]]:
    # From recorded feedback, pick the BINARY_OP / COMPARE_OP sites that stayed monomorphic-int (or -float, for
    # arithmetic) with a fast-path operator. The plan value is '<kind>:<op>' - 'int:add', 'float:mul', 'cmp:csltl' -
    # naming the fast-path family and the machine op; the lowering dispatches on the family prefix.
    #
    # Also returns const_rhs: {offset -> small-int value} for int sites whose right operand is a LOAD_SMALL_INT constant
    # immediately before the op (same block, so it directly feeds the right operand). Such an operand is a known compact
    # int - its type/compact guard and unbox fold away, leaving only the variable (left) operand to guard. This is a
    # first, deopt-free increment of the block analysis that feeds specialization (the `i + 1` / `i < 10` shape).
    readout = fb.readout()
    out: dict[int, str] = {}
    const_rhs: dict[int, int] = {}

    for block in decoded.blocks:
        for k, instr in enumerate(block.instrs):
            site = readout.get(instr.offset)
            name = instr.opinfo.name
            if site is not None and name == 'STORE_SUBSCR' and len(site.operands) == 3:
                # CPython's STORE_SUBSCR_LIST_INT (docs/45): the container and index types decide; the value is any
                if site.operands[1].type is list and site.operands[2].type is int:
                    out[instr.offset] = 'store:list_int'
                continue
            if site is None or not site.is_monomorphic:
                continue

            types_ = {o.type for o in site.operands}

            if name == 'BINARY_OP' and instr.oparg == _NB_SUBSCR and len(site.operands) == 2:
                # CPython's BINARY_OP_SUBSCR_LIST_INT / _TUPLE_INT (docs/45)
                entry = _SUBSCR_KINDS.get((site.operands[0].type, site.operands[1].type))  # type: ignore[arg-type]

            elif name == 'BINARY_OP' and types_ == {int}:
                op = _INT_BINOP_OPS.get(instr.oparg)
                entry = f'int:{op}' if op else None

            elif name == 'BINARY_OP' and types_ == {float}:
                op = _FLOAT_BINOP_OPS.get(instr.oparg)
                entry = f'float:{op}' if op else None

            elif name == 'BINARY_OP' and types_ == {int, float}:
                # mixed int-OP-float: the result is a float (int coerced to double). Record which operand (L/R) is the
                # int one to coerce; the machine op keeps operand order (matters for sub). add/sub/mul only.
                op = _FLOAT_BINOP_OPS.get(instr.oparg)
                entry = f'floatmix:{op}:{"L" if site.operands[0].type is int else "R"}' if op else None

            elif name == 'COMPARE_OP' and types_ == {int}:
                mnem = _INT_CMP_OPS.get(instr.oparg >> 5)
                entry = f'cmp:{mnem}' if mnem else None

            elif name == 'COMPARE_OP' and types_ == {str} and (instr.oparg >> 5) in (2, 3):
                # two strs compared for equality (docs/54): _PyUnicode_Equal, C only - `check.equal(a, b)`'s body
                entry = 'scmp:eq' if (instr.oparg >> 5) == 2 else 'scmp:ne'

            elif name == 'COMPARE_OP' and float in types_ and types_ <= {int, float}:
                # two floats, or a float and a compact int (exactly a double): 'fcmp:<mnem>[:L|:R]', the int's side
                mnem = _FLOAT_CMP_OPS.get(instr.oparg >> 5)
                side = '' if types_ == {float} else ':L' if site.operands[0].type is int else ':R'
                entry = f'fcmp:{mnem}{side}' if mnem else None

            elif name == 'TO_BOOL' and len(types_) == 1:
                # CPython's TO_BOOL_BOOL / _INT / _NONE / _STR / _LIST (docs/43)
                entry = _TO_BOOL_KINDS.get(next(iter(types_)))  # type: ignore[arg-type]

            else:
                entry = None

            if entry is None:
                continue

            out[instr.offset] = entry
            # fold an int right-operand that a directly-preceding LOAD_SMALL_INT produced (its oparg IS the value).
            if entry.startswith(('int:', 'cmp:')) and k > 0 and block.instrs[k - 1].opinfo.name == 'LOAD_SMALL_INT':
                const_rhs[instr.offset] = block.instrs[k - 1].oparg

    return out, const_rhs
