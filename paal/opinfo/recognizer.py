"""
The recipe auto-recognizer: derive an opcode's recipe (a tuple of Intrinsics) from its pyops uop body, instead of
hand-authoring it in recipes.py. This is a token-pattern transpiler over the uop's statement AST - NOT a C compiler. It
recognizes a fixed, growing set of stereotyped `bytecodes.c` idioms and emits the matching intrinsics; it returns
`Unrecognized` for anything outside that set, so the caller falls back to a hand-authored override. Fail-closed is the
whole point: the recognizer never guesses, preserving the tier's "refuse, never miscompile" invariant.

pyops parses each uop body into a statement AST (`BlockStmt` of `SimpleStmt`/`IfStmt`/... - see pyops/parsing.py), but
expressions inside a statement are flat `list[Token]`. So the recognizer walks statements and pattern-matches the token
runs, leaning on pyops' pre-computed facts: `Properties` (error modes, oparg, escaping calls) and the stack effect.

v1 handles the straight-line idioms (the shape of LOAD_FAST/BINARY_OP/GET_ITER/STORE_FAST/...): stackref
borrow/dup/new/steal/close, load/store-local, the frame-const macro, NULL push, and leaf/leaf-table calls with a
NULL-result error. It defers (returns Unrecognized) on: oparg-conditional bodies (v2), the int-error + bool
materialization shim family (v3), variable-arity stack windows and runtime control flow (permanently bespoke).
"""
from ..pyops.analyzer import Uop
from ..pyops.lexer import Token
from ..pyops.parsing import BlockStmt
from ..pyops.parsing import IfStmt
from ..pyops.parsing import MacroIfStmt
from ..pyops.parsing import SimpleStmt
from ..pyops.parsing import Stmt
from ..utils import dataclasses as dc
from .intrinsics import AsObjectBorrow
from .intrinsics import AsObjectSteal
from .intrinsics import BoolFromInt
from .intrinsics import Borrow
from .intrinsics import Close
from .intrinsics import Dup
from .intrinsics import Frame
from .intrinsics import Identity
from .intrinsics import Intrinsic
from .intrinsics import LeafCall
from .intrinsics import LeafCallInt
from .intrinsics import LeafCallTable
from .intrinsics import LoadLocal
from .intrinsics import New
from .intrinsics import Null
from .intrinsics import Oparg
from .intrinsics import OpargExpr
from .intrinsics import OpargHi
from .intrinsics import OpargLo
from .intrinsics import Operand
from .intrinsics import Ref
from .intrinsics import Steal
from .intrinsics import StoreLocal
from .intrinsics import Tstate
from .intrinsics import XClose


##


@dc.dataclass(frozen=True, slots=True)
class Unrecognized:
    """Why the recognizer declined to derive a recipe (the caller falls back to a hand-authored override)."""

    reason: str
    detail: str = ''


# Exported CPython C-API functions the DSL body invokes that the generated code may call *directly* (by address,
# resolved via ctypes.pythonapi in paal.symbols) - no `paal_*` shim, no native round-trip. To qualify, a leaf must be an
# exported symbol whose signature is already a straight (PyObject* ... -> PyObject*) call. A leaf not listed here is not
# recognizable (fail closed); widening coverage for such a leaf is just adding its name here (the recipe comes free).
_DIRECT_LEAVES: frozenset[str] = frozenset({
    'PyNumber_Negative',
    'PyNumber_Invert',
    'PyObject_Format',
})

# Exported CPython functions returning a C int (0/1, or -1 on error) that the generated code calls directly, feeding a
# BoolFromInt. The predicate ops (TO_BOOL/CONTAINS_OP) reach these with no bool-materializing shim; the `< 0` error is
# handled by LeafCallInt. Py_Is (identity) is a macro, not a symbol, so it is recognized separately as an Identity node.
_DIRECT_INT_LEAVES: frozenset[str] = frozenset({
    'PyObject_IsTrue',
    'PySequence_Contains',
    'PyObject_SetAttr',   # STORE_ATTR
    'PyObject_DelItem',   # DELETE_SUBSCR
    'PyObject_DelAttr',   # DELETE_ATTR
})

# uop parts that carry no operand-stack semantics we model; skipped when picking an instruction's single semantic uop.
_NOISE_UOP_PREFIXES = (
    '_SPECIALIZE_',
    '_GUARD_',
    '_RECORD_',
)
_NOISE_UOP_NAMES = frozenset({
    '_CHECK_PERIODIC',
    '_CHECK_PERIODIC_AT_END',
    '_CHECK_PERIODIC_IF_NOT_YIELD_FROM',
    '_MAKE_HEAP_SAFE',
    '_MAYBE_EXPAND_METHOD',
})

# statement-leading identifiers that are pure noise (no operand-stack effect).
_NOISE_CALLS = frozenset({
    'assert',
    'DEAD',
    'INPUTS_DEAD',
    'DECREF_INPUTS',
    'STAT_INC',
})

# error-exit calls that appear as the body of an `if (X == NULL) { ... }` (equivalent to ERROR_IF(X == NULL)).
_ERROR_EXITS = frozenset({
    'ERROR_NO_POP',
    'ERROR_IF',
})

# _PyStackRef_* wrappers that map to a single-input intrinsic producing a value.
_STACKREF_VALUE_OPS: frozendict[str, type[Intrinsic]] = frozendict({
    'PyStackRef_DUP': Dup,
    'PyStackRef_Borrow': Borrow,
    'PyStackRef_FromPyObjectBorrow': Borrow,
    'PyStackRef_AsPyObjectBorrow': AsObjectBorrow,
    'PyStackRef_AsPyObjectSteal': AsObjectSteal,
    'PyStackRef_MakeHeapSafe': AsObjectSteal,   # owning hand-off, same as steal for our purposes
    'PyStackRef_FromPyObjectNew': New,
    'PyStackRef_FromPyObjectSteal': Steal,
})


@dc.dataclass(slots=True)
class _Env:
    # names that are operand-stack inputs (Refs)
    stack_inputs: frozenset[str]
    # names produced by intrinsics (temps) or inputs
    values: set[str] = dc.field(default_factory=set)
    # names bound to an oparg expression
    opargs: dict[str, OpargExpr] = dc.field(default_factory=dict)
    # int flag name -> an oparg bit xored into it
    inverts: dict[str, OpargExpr] = dc.field(default_factory=dict)


class _FailError(Exception):
    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(reason)
        self.unrecognized = Unrecognized(reason, detail)


def _meaningful_uops(instr: object) -> list[Uop]:
    return [
        p for p in instr.parts  # type: ignore[attr-defined]
        if isinstance(p, Uop)
        and not p.name.startswith(_NOISE_UOP_PREFIXES)
        and p.name not in _NOISE_UOP_NAMES
    ]


def trailing_pop_tops(instr: object) -> int:
    """Count trailing `_POP_TOP` uops in a macro that close dead outputs pushed by the preceding semantic uop."""

    uops = _meaningful_uops(instr)
    if len(uops) > 1 and all(u.name == '_POP_TOP' for u in uops[1:]):
        return len(uops) - 1
    return 0


def semantic_uop(instr: object) -> Uop | None:
    """Pick an instruction's single semantic uop, skipping specialization/guard/periodic/trailing-POP_TOP noise."""

    uops = _meaningful_uops(instr)
    if len(uops) == 1:
        return uops[0]
    if len(uops) > 1 and all(u.name == '_POP_TOP' for u in uops[1:]):
        return uops[0]
    return None


##
# token helpers: expressions are flat token lists, so the recognizer does its own tiny matching over them.


def _texts(tokens: list[Token]) -> list[str]:
    return [t.text for t in tokens]


def _split_top_commas(tokens: list[Token]) -> list[list[Token]]:
    """Split a token run on top-level commas (depth 0 w.r.t. ()/[])."""

    out: list[list[Token]] = [[]]
    depth = 0
    for t in tokens:
        if t.text in ('(', '['):
            depth += 1
        elif t.text in (')', ']'):
            depth -= 1
        if t.text == ',' and depth == 0:
            out.append([])
        else:
            out[-1].append(t)
    return out if out != [[]] else []


def _match_call(tokens: list[Token]) -> tuple[str, list[list[Token]]] | None:
    """`name ( arg , arg , ... )` -> (name, [arg-token-runs]); None if the run isn't exactly a single call."""

    if len(tokens) < 3 or tokens[0].kind != 'IDENTIFIER' or tokens[1].text != '(' or tokens[-1].text != ')':
        return None
    # ensure the opening paren matches the closing one (i.e. the whole run is one call, not `a(...) + b(...)`)
    depth = 0
    for i, t in enumerate(tokens):
        if t.text == '(':
            depth += 1
        elif t.text == ')':
            depth -= 1
            if depth == 0 and i != len(tokens) - 1:
                return None
    inner = tokens[2:-1]
    return tokens[0].text, ([] if not inner else _split_top_commas(inner))


def _match_table_call(tokens: list[Token]) -> tuple[str, list[Token], list[list[Token]]] | None:
    """`table [ index ] ( args )` -> (table, index-tokens, [arg-runs]); None otherwise."""

    if len(tokens) < 4 or tokens[0].kind != 'IDENTIFIER' or tokens[1].text != '[':
        return None
    depth = 0
    close = None
    for i, t in enumerate(tokens):
        if t.text == '[':
            depth += 1
        elif t.text == ']':
            depth -= 1
            if depth == 0:
                close = i
                break
    if close is None or close + 1 >= len(tokens) or tokens[close + 1].text != '(':
        return None
    call = _match_call([tokens[0], *tokens[close + 1:]])
    if call is None:
        return None
    return tokens[0].text, tokens[2:close], call[1]


def _oparg_expr(tokens: list[Token], env: _Env) -> OpargExpr | None:
    """Recognize `oparg`, `oparg >> 4`, `oparg & 15`, or a name previously bound to one of those."""

    txt = _texts(tokens)
    if txt == ['oparg']:
        return Oparg()
    if txt == ['oparg', '>>', '4']:
        return OpargHi()
    if txt == ['oparg', '&', '15']:
        return OpargLo()
    if len(txt) == 1 and txt[0] in env.opargs:
        return env.opargs[txt[0]]
    return None


class _Recognizer:
    def __init__(self, uop: Uop, trailing_pops: int = 0) -> None:
        self._uop = uop
        self._trailing_pops = trailing_pops
        self._popped_out_names: tuple[str, ...] = (
            tuple(s.name for s in uop.stack.outputs[-trailing_pops:]) if trailing_pops else ()
        )
        self._popped_refs: dict[str, str] = {}
        self._env = _Env(stack_inputs=frozenset(s.name for s in uop.stack.inputs))
        self._env.values.update(self._env.stack_inputs)
        self._body: list[Intrinsic] = []
        # value name -> index in self._body of the intrinsic producing it
        self._by_out: dict[str, int] = {}
        # per-op fresh-temp counter (deterministic names for the checked-in table)
        self._n = 0

    # emit

    def _emit(self, intr: Intrinsic) -> None:
        out = getattr(intr, 'out', None)
        if out is not None:
            self._env.values.add(out)
            self._by_out[out] = len(self._body)
        self._body.append(intr)

    # operand resolution (a token run used as a call argument)

    def _operand(self, tokens: list[Token]) -> Operand:
        txt = _texts(tokens)
        if txt == ['tstate']:
            return Tstate()
        if txt == ['frame']:
            return Frame()
        oe = _oparg_expr(tokens, self._env)
        if oe is not None:
            return oe
        if len(txt) == 1 and txt[0] in self._env.values:
            return Ref(name=txt[0])
        # a nested `PyStackRef_AsPyObjectBorrow(x)` argument: hoist it to an intrinsic and use its result
        call = _match_call(tokens)
        if call is not None and call[0] in _STACKREF_VALUE_OPS and len(call[1]) == 1:
            hoisted = self._fresh('t')
            self._value_op(call[0], call[1][0], hoisted)
            return Ref(name=hoisted)
        raise _FailError('operand', ' '.join(txt))

    def _fresh(self, prefix: str) -> str:
        self._n += 1
        return f'{prefix}{self._n}'

    # the value that a _PyStackRef_* wrapper reads (a stack/temp name, or GETLOCAL(...) -> LoadLocal first)

    def _ref_arg(self, tokens: list[Token]) -> str:
        call = _match_call(tokens)
        if call is not None and call[0] == 'GETLOCAL' and len(call[1]) == 1:
            oe = _oparg_expr(call[1][0], self._env)
            if oe is None:
                raise _FailError('getlocal-index', ' '.join(_texts(tokens)))
            local = self._fresh('local')
            self._emit(LoadLocal(index=oe, out=local))
            return local
        txt = _texts(tokens)
        if len(txt) == 1 and txt[0] in self._env.values:
            return txt[0]
        raise _FailError('ref-arg', ' '.join(txt))

    def _value_op(self, op: str, arg_tokens: list[Token], out: str) -> None:
        kind = _STACKREF_VALUE_OPS[op]
        ref = self._ref_arg(arg_tokens)
        if kind in (New, Steal):
            self._emit(kind(obj=ref, out=out))
        else:
            self._emit(kind(ref=ref, out=out))  # type: ignore[call-arg]

    # right-hand side of an assignment `name = <rhs> ;`

    def _assign(self, name: str, rhs: list[Token]) -> None:
        txt = _texts(rhs)

        if txt == ['PyStackRef_NULL']:
            self._emit(Null(out=name))
            return

        # 3.15 macros move input/local closing into trailing `_POP_TOP` uops via `trash = src;`.
        if name in self._popped_out_names and len(txt) == 1 and txt[0] in self._env.values:
            self._popped_refs[name] = txt[0]
            return

        # bool materialization: `<flag> [^ oparg] ? PyStackRef_True : PyStackRef_False`
        cond = _match_bool_ternary(rhs)
        if cond is not None:
            flag, invert = self._bool_cond(cond)
            self._emit(BoolFromInt(flag=flag, out=name, invert=invert))
            return

        # an oparg binding: `oparg1 = oparg >> 4`
        oe = _oparg_expr(rhs, self._env)
        if oe is not None:
            self._env.opargs[name] = oe
            return

        # a trailing `^ <opargexpr>` negate bit (the invert flag of IS_OP, folded into the int expression)
        base, xor = self._split_xor(rhs)
        call = _match_call(base)
        if call is not None:
            fn, args = call

            if xor is not None and fn != 'Py_Is' and fn not in _DIRECT_INT_LEAVES:
                raise _FailError('unexpected-xor', fn)

            if fn in _STACKREF_VALUE_OPS and len(args) == 1:
                self._value_op(fn, args[0], name)
                return

            if fn == 'GETLOCAL' and len(args) == 1:
                oe2 = _oparg_expr(args[0], self._env)
                if oe2 is None:
                    raise _FailError('getlocal-index', ' '.join(txt))
                self._emit(LoadLocal(index=oe2, out=name))
                return

            if fn == 'GETITEM' and len(args) == 2 and _texts(args[0]) in (['FRAME_CO_CONSTS'], ['FRAME_CO_NAMES']):
                oe3 = _oparg_expr(args[1], self._env)
                if oe3 is None:
                    raise _FailError('getitem-index', ' '.join(txt))
                shim = 'll_frame_const' if _texts(args[0]) == ['FRAME_CO_CONSTS'] else 'll_frame_name'
                self._emit(LeafCall(sym=shim, args=(Frame(), oe3), out=name))
                return

            if fn in _DIRECT_LEAVES:
                # call the exported CPython symbol directly; paal.symbols resolves its address at compile time
                self._emit(LeafCall(sym=fn, args=tuple(self._operand(a) for a in args), out=name))
                return

            if fn == 'Py_Is' and len(args) == 2:
                self._emit(Identity(left=self._operand_ref(args[0]), right=self._operand_ref(args[1]), out=name))
                if xor is not None:
                    self._env.inverts[name] = xor
                return

            if fn in _DIRECT_INT_LEAVES:
                self._emit(LeafCallInt(sym=fn, args=tuple(self._operand(a) for a in args), out=name))
                if xor is not None:
                    self._env.inverts[name] = xor
                return

            raise _FailError('unknown-call', fn)

        table = _match_table_call(base)
        if table is not None:
            tbl, index, args = table
            oe4 = _oparg_expr(index, self._env)
            if tbl != '_PyEval_BinaryOps' or oe4 is None:
                raise _FailError('unknown-table', tbl)
            self._emit(LeafCallTable(
                table=tbl, index=oe4, args=tuple(self._operand(a) for a in args), out=name,
            ))
            return

        raise _FailError('unknown-rhs', ' '.join(txt))

    def _split_xor(self, tokens: list[Token]) -> tuple[list[Token], OpargExpr | None]:
        # split a top-level `... ^ <opargexpr>` into (base, oparg bit); (tokens, None) if there is no top-level xor.
        x = _top_index(tokens, '^')
        if x is None:
            return tokens, None
        oe = _oparg_expr(tokens[x + 1:], self._env)
        if oe is None:
            raise _FailError('xor-rhs', ' '.join(_texts(tokens[x + 1:])))
        return tokens[:x], oe

    def _bool_cond(self, cond: list[Token]) -> tuple[str, OpargExpr | None]:
        # the condition of a bool ternary: a single int flag, optionally `flag ^ oparg`, plus any xor recorded when the
        # flag was produced (IS_OP folds the xor into the Py_Is expression, CONTAINS_OP into the ternary condition).
        base, xor = self._split_xor(_strip_outer_parens(cond))
        txt = _texts(base)
        if len(txt) != 1 or txt[0] not in self._env.values:
            raise _FailError('bool-cond', ' '.join(_texts(cond)))
        flag = txt[0]
        recorded = self._env.inverts.get(flag)
        if xor is not None and recorded is not None:
            raise _FailError('double-invert', flag)
        return flag, xor if xor is not None else recorded

    def _operand_ref(self, tokens: list[Token]) -> str:
        op = self._operand(tokens)
        if not isinstance(op, Ref):
            raise _FailError('identity-operand', ' '.join(_texts(tokens)))
        return op.name

    # a single SimpleStmt (a flat token run ending in ';')

    def _stmt(self, tokens: list[Token]) -> None:
        toks = [t for t in tokens if t.kind != 'COMMENT']
        while toks and toks[-1].text == ';':
            toks = toks[:-1]
        if not toks:
            return

        # `(void) expr;` silence-unused cast (e.g. POP_ITER's `(void)index_or_null;`).
        if len(toks) >= 4 and _texts(toks[:3]) == ['(', 'void', ')']:
            return

        # noise: assert(...), DEAD(...), INPUTS_DEAD(), STAT_INC(...), DECREF_INPUTS()
        if toks[0].kind == 'IDENTIFIER' and toks[0].text in _NOISE_CALLS and (len(toks) < 2 or toks[1].text == '('):
            if toks[0].text == 'DECREF_INPUTS':
                self._decref_inputs()
            return

        # ERROR_IF(cond): attach may_error to the leaf that produced the tested value, else fail closed
        if toks[0].text == 'ERROR_IF' and len(toks) >= 3 and toks[1].text == '(':
            self._error_if(toks[2:-1])
            return

        # a close: PyStackRef_CLOSE(x) / PyStackRef_XCLOSE(x)
        call = _match_call(toks)
        if call is not None and call[0] in ('PyStackRef_CLOSE', 'PyStackRef_XCLOSE') and len(call[1]) == 1:
            ref = self._ref_arg(call[1][0])
            self._emit((Close if call[0] == 'PyStackRef_CLOSE' else XClose)(ref=ref))
            return

        # store-into-local: GETLOCAL(oparg) = value
        if call is None and toks[0].text == 'GETLOCAL':
            eq = _top_eq(toks)
            if eq is not None:
                lhs, rhs = toks[:eq], toks[eq + 1:]
                lcall = _match_call(lhs)
                if lcall is not None and lcall[0] == 'GETLOCAL' and len(lcall[1]) == 1:
                    oe = _oparg_expr(lcall[1][0], self._env)
                    if oe is not None:
                        # GETLOCAL(oparg) = PyStackRef_NULL (LOAD_FAST_AND_CLEAR clears the local); else a stored value.
                        if _texts(rhs) == ['PyStackRef_NULL']:
                            z = self._fresh('null')
                            self._emit(Null(out=z))
                            self._emit(StoreLocal(index=oe, ref=z))
                            return
                        self._emit(StoreLocal(index=oe, ref=self._ref_arg(rhs)))
                        return
            raise _FailError('store-local', ' '.join(_texts(toks)))

        # an assignment `[type...] name = rhs`
        eq = _top_eq(toks)
        if eq is not None:
            name_tok = toks[eq - 1]
            if name_tok.kind != 'IDENTIFIER':
                raise _FailError('assign-lhs', ' '.join(_texts(toks)))
            self._assign(name_tok.text, toks[eq + 1:])
            return

        raise _FailError('statement', ' '.join(_texts(toks)))

    def _error_if(self, cond: list[Token]) -> None:
        txt = _texts(cond)
        # `<name>` alone or `<name> != 0`: a C-int leaf's nonzero (-1) error sentinel (SetAttr/DelItem return 0/-1).
        if (len(txt) == 1 or txt[1:] in (['!=', '0'], ['<', '0'])) and txt[0] in self._by_out:
            idx = self._by_out[txt[0]]
            leaf = self._body[idx]
            if isinstance(leaf, LeafCallInt):
                self._body[idx] = dc.replace_(leaf, may_error=True)
                return
        # `<name> == NULL`: a NULL-returning leaf errored.
        if len(txt) == 3 and txt[1] == '==' and txt[2] == 'NULL' and txt[0] in self._by_out:
            idx = self._by_out[txt[0]]
            if isinstance(self._body[idx], (LeafCall, LeafCallTable)):
                self._body[idx] = dc.replace_(self._body[idx], may_error=True)
                return
        raise _FailError('error-shape', ' '.join(txt))

    def _decref_inputs(self) -> None:
        # DECREF_INPUTS(): close every input the op consumes (not peeked), in stack order.
        for s in self._uop.stack.inputs:
            if not s.peek and s.used:
                self._emit(Close(ref=s.name))

    def _if_stmt(self, st: IfStmt) -> None:
        # The only if we recognize is the error idiom `if (X == NULL) { ERROR_NO_POP()/ERROR_IF(true); }` or
        # `if (X < 0) { ERROR_NO_POP()/ERROR_IF(true); }`, equivalent to ERROR_IF(...): mark the leaf producing X as
        # may_error. Anything else (oparg-conditional pushes, real branches) is deferred.
        if st.else_body is not None:
            raise _FailError('if-else', ' '.join(_texts(st.condition)))
        inner = _strip_outer_parens(list(st.condition))
        itxt = _texts(inner)
        body = st.body.body if isinstance(st.body, BlockStmt) else [st.body]
        if len(itxt) == 3 and itxt[1] == '==' and itxt[2] == 'NULL' and _is_error_exit(body):
            self._mark_may_error(itxt[0], (LeafCall, LeafCallTable))
            return
        if len(itxt) == 3 and itxt[1] == '<' and itxt[2] == '0' and _is_error_exit(body):
            self._mark_may_error(itxt[0], (LeafCallInt,))
            return
        raise _FailError('if-shape', ' '.join(itxt))

    def _mark_may_error(self, value: str, kinds: tuple[type[Intrinsic], ...]) -> None:
        idx = self._by_out.get(value)
        if idx is None or not isinstance(self._body[idx], kinds):
            raise _FailError('error-target', value)
        self._body[idx] = dc.replace_(self._body[idx], may_error=True)

    def _walk(self, stmts: list[Stmt]) -> None:
        for st in stmts:
            if isinstance(st, SimpleStmt):
                self._stmt(list(st.contents))
            elif isinstance(st, MacroIfStmt):
                # #if/#ifdef blocks are conditional-compilation of non-semantic code (specialization writeback, stats).
                # Drop them, but fail closed if a dropped block would touch operand-stack state we'd be skipping.
                if _touches_stack(st, self._env):
                    raise _FailError('macro-if-stack', ' '.join(_texts(list(st.tokens()))[:12]))
            elif isinstance(st, IfStmt):
                self._if_stmt(st)
            else:
                raise _FailError('stmt-type', type(st).__name__)

    def run(self) -> tuple[Intrinsic, ...]:
        self._walk(self._uop.body.body)
        if self._trailing_pops:
            for out_name in reversed(self._popped_out_names):
                ref = self._popped_refs.get(out_name)
                if ref is None:
                    raise _FailError('popped-output-unassigned', out_name)
                self._emit((Close if ref in self._env.stack_inputs else XClose)(ref=ref))
        return tuple(self._body)


def _top_eq(tokens: list[Token]) -> int | None:
    """Index of the top-level single `=` (assignment), or None. Skips ==, <=, >=, !=."""

    depth = 0
    for i, t in enumerate(tokens):
        if t.text in ('(', '['):
            depth += 1
        elif t.text in (')', ']'):
            depth -= 1
        elif t.text == '=' and depth == 0:
            return i
    return None


def _top_index(tokens: list[Token], sym: str) -> int | None:
    """Index of the first top-level (paren/bracket depth 0) token whose text is `sym`, or None."""

    depth = 0
    for i, t in enumerate(tokens):
        if t.text in ('(', '['):
            depth += 1
        elif t.text in (')', ']'):
            depth -= 1
        elif t.text == sym and depth == 0:
            return i
    return None


def _match_bool_ternary(tokens: list[Token]) -> list[Token] | None:
    """`COND ? PyStackRef_True : PyStackRef_False` -> the COND tokens; None otherwise (the bool-materialize idiom)."""

    q = _top_index(tokens, '?')
    if q is None:
        return None
    c = _top_index(tokens[q + 1:], ':')
    if c is None:
        return None
    c += q + 1
    if _texts(tokens[q + 1:c]) == ['PyStackRef_True'] and _texts(tokens[c + 1:]) == ['PyStackRef_False']:
        return tokens[:q]
    return None


def _strip_outer_parens(tokens: list[Token]) -> list[Token]:
    if len(tokens) >= 2 and tokens[0].text == '(' and tokens[-1].text == ')':
        return tokens[1:-1]
    return tokens


def _is_error_exit(stmts: list[Stmt]) -> bool:
    """True if `stmts` is a single error-exit statement: ERROR_NO_POP(); or ERROR_IF(true);."""

    reals = [s for s in stmts if not (isinstance(s, SimpleStmt) and all(t.kind == 'COMMENT' for t in s.contents))]
    if len(reals) != 1 or not isinstance(reals[0], SimpleStmt):
        return False
    head = reals[0].contents[0]
    return head.kind == 'IDENTIFIER' and head.text in _ERROR_EXITS


def _touches_stack(node: Stmt, env: _Env) -> bool:
    """Conservatively, whether a (to-be-dropped) block would assign an output/temp or close a stack input."""

    return any(
        t.kind == 'IDENTIFIER' and (t.text.startswith('PyStackRef_') or t.text == 'GETLOCAL')
        for t in node.tokens()
    )


##


def recognize(uop: Uop, *, trailing_pops: int = 0) -> tuple[Intrinsic, ...] | Unrecognized:
    """Derive a recipe body from a uop, or Unrecognized. Fail-closed - see the gate below."""

    # Gate: only STRUCTURAL rejections here. pyops Properties are computed over the whole body including the
    # specialization/stats code we drop (so needs_this/escapes/... are unreliable) - the statement walk is the real
    # filter and fails closed on anything it can't translate (SYNC_SP, DEOPT_IF, JUMPBY, unknown calls, ...).
    if any(_size_of(s) not in ('', '1') for s in (*uop.stack.inputs, *uop.stack.outputs)):
        return Unrecognized('array-stack')  # variable-arity windows (CALL/BUILD_*) stay bespoke

    try:
        body = _Recognizer(uop, trailing_pops=trailing_pops).run()
    except _FailError as f:
        return f.unrecognized
    return body


def _size_of(item: object) -> str:
    return getattr(item, 'size', '') or ''
