"""
Hand-authored opcode recipe OVERRIDES: the opcode-semantics IR for the bytecodes the auto-recognizer (paal.opinfo
.recognizer) cannot derive from the pyops uop body and so falls back to here. The straight-line ops (LOAD_FAST,
BINARY_OP, GET_ITER, STORE_FAST, ...) are no longer hand-authored - the recognizer transcribes their DSL bodies. What
remains are the shapes it defers on: bespoke variable-arity / control-flow ops (CALL, FOR_ITER, BUILD_*, the jumps,
RETURN_VALUE), oparg-conditional pushes (LOAD_GLOBAL, LOAD_ATTR), and the int-error + bool-materialization "shim-fold"
family (TO_BOOL, COMPARE_OP, IS_OP, CONTAINS_OP, UNARY_NOT) plus LOAD_SMALL_INT's immortal-array load.

This module is build-time INPUT to the codegen - never imported at runtime. `_gen.SUPPORTED` lists every compiled op;
for each, `_gen` uses this override if present, else the recognizer. Both go through the same validation into the
single declarative runtime table `_op_infos.py`. Recipes reproduce an opcode's stack effect + value semantics, not its
full DSL body (specialization/quickening is ignored).
"""
import dataclasses as dc

from .intrinsics import AsObjectBorrow
from .intrinsics import AsObjectSteal
from .intrinsics import BuildContainer
from .intrinsics import Close
from .intrinsics import DoCall
from .intrinsics import ForIter
from .intrinsics import Frame
from .intrinsics import Intrinsic
from .intrinsics import IsFalse
from .intrinsics import IsTrue
from .intrinsics import LeafCall
from .intrinsics import Null
from .intrinsics import Oparg
from .intrinsics import Ref
from .intrinsics import Steal
from .intrinsics import Tstate


##


@dc.dataclass(frozen=True, kw_only=True)
class Recipe:
    semantic_uop: str               # the pyops uop whose stack effect/properties this recipe is validated against
    body: tuple[Intrinsic, ...]
    control: str = 'next'           # how the op ends its block: 'next'|'return'|'jump'|'branch' (see OpInfo)
    branch_flag: str = ''           # for control=='branch', the recipe-local word to jnz on
    also_uops: tuple[str, ...] = ()  # extra append-only uops whose pushes join the stack shape (LOAD_GLOBAL's null)


# Insertion order is preserved into the generated table (author-controlled, deterministic). Formatted to match the
# generated _op_infos.py: every field/element on its own line; empty () and no-arg nodes stay inline.
RECIPES: dict[str, Recipe] = {

    'LOAD_SMALL_INT': Recipe(
        semantic_uop='_LOAD_SMALL_INT',
        body=(
            LeafCall(
                sym='paal_small_int',
                args=(
                    Oparg(),
                ),
                out='value',
            ),
        ),
    ),

    # UNARY_NOT: value is already a bool (a preceding TO_BOOL guarantees it); flip it. No error, and value is an
    # immortal bool (DEAD, not closed). Shim-fold: paal_unary_not materializes the bool, so it stays an override.
    'UNARY_NOT': Recipe(
        semantic_uop='_UNARY_NOT',
        body=(
            AsObjectBorrow(
                ref='value',
                out='value_o',
            ),
            LeafCall(
                sym='paal_unary_not',
                args=(
                    Ref(
                        name='value_o',
                    ),
                ),
                out='res_o',
            ),
            Steal(
                obj='res_o',
                out='res',
            ),
        ),
    ),

    # IS_OP: identity compare xor the negate bit. Pure (no error); result is an immortal bool.
    'IS_OP': Recipe(
        semantic_uop='_IS_OP',
        body=(
            AsObjectBorrow(
                ref='left',
                out='left_o',
            ),
            AsObjectBorrow(
                ref='right',
                out='right_o',
            ),
            LeafCall(
                sym='paal_is',
                args=(
                    Ref(
                        name='left_o',
                    ),
                    Ref(
                        name='right_o',
                    ),
                    Oparg(),
                ),
                out='b_o',
            ),
            Steal(
                obj='b_o',
                out='b',
            ),
            Close(
                ref='left',
            ),
            Close(
                ref='right',
            ),
        ),
    ),

    # CONTAINS_OP: (left in right) xor the negate bit. paal_contains folds PySequence_Contains + the <0 error + the
    # bool coercion into one leaf (immortal bool / NULL), mirroring COMPARE_OP.
    'CONTAINS_OP': Recipe(
        semantic_uop='_CONTAINS_OP',
        body=(
            AsObjectBorrow(
                ref='left',
                out='left_o',
            ),
            AsObjectBorrow(
                ref='right',
                out='right_o',
            ),
            LeafCall(
                sym='paal_contains',
                args=(
                    Tstate(),
                    Ref(
                        name='left_o',
                    ),
                    Ref(
                        name='right_o',
                    ),
                    Oparg(),
                ),
                out='b_o',
                may_error=True,
            ),
            Steal(
                obj='b_o',
                out='b',
            ),
            Close(
                ref='left',
            ),
            Close(
                ref='right',
            ),
        ),
    ),

    'RETURN_VALUE': Recipe(
        semantic_uop='_RETURN_VALUE',
        control='return',
        body=(
            AsObjectSteal(
                ref='retval',
                out='res',
            ),
        ),
    ),

    # CALL is variable-arity ([callable, self_or_null, args[oparg]] -- res); DoCall marks the lowerer's bespoke path.
    'CALL': Recipe(
        semantic_uop='_DO_CALL',
        body=(
            DoCall(
                out='res',
            ),
        ),
    ),

    # Container builds are variable-arity (values[oparg], or values[oparg*2] pairs for MAP); BuildContainer marks the
    # lowerer's bespoke path. Subscript reads (x[i]) need no recipe - they are BINARY_OP with the '[]' operator.
    'BUILD_LIST': Recipe(
        semantic_uop='_BUILD_LIST',
        body=(
            BuildContainer(
                out='list',
                shim='paal_build_list',
            ),
        ),
    ),

    'BUILD_TUPLE': Recipe(
        semantic_uop='_BUILD_TUPLE',
        body=(
            BuildContainer(
                out='tup',
                shim='paal_build_tuple',
            ),
        ),
    ),

    'BUILD_SET': Recipe(
        semantic_uop='_BUILD_SET',
        body=(
            BuildContainer(
                out='set',
                shim='paal_build_set',
            ),
        ),
    ),

    'BUILD_MAP': Recipe(
        semantic_uop='_BUILD_MAP',
        body=(
            BuildContainer(
                out='map',
                shim='paal_build_map',
            ),
        ),
    ),

    # STORE_SUBSCR: container[sub] = v. Fixed three inputs, no output - a standard recipe.
    'STORE_SUBSCR': Recipe(
        semantic_uop='_STORE_SUBSCR',
        body=(
            AsObjectBorrow(
                ref='container',
                out='container_o',
            ),
            AsObjectBorrow(
                ref='sub',
                out='sub_o',
            ),
            AsObjectBorrow(
                ref='v',
                out='v_o',
            ),
            LeafCall(
                sym='paal_setitem',
                args=(
                    Ref(
                        name='container_o',
                    ),
                    Ref(
                        name='sub_o',
                    ),
                    Ref(
                        name='v_o',
                    ),
                ),
                out='ok',
                may_error=True,
            ),
            Close(
                ref='v',
            ),
            Close(
                ref='container',
            ),
            Close(
                ref='sub',
            ),
        ),
    ),

    # FOR_ITER (iter -- iter, next): iter stays (pass-through output); ForIter marks the bespoke branch that pushes
    # `next` and falls through on success, jumps to the loop exit on exhaustion, or to the error exit on a real error.
    'FOR_ITER': Recipe(
        semantic_uop='_FOR_ITER',
        control='for_iter',
        body=(
            ForIter(
                out='next',
            ),
        ),
    ),

    # END_FOR closes the leftover value. In a plain loop it is dead code (FOR_ITER's exhausted jump skips it), but it is
    # still decoded, so it needs a recipe. POP_ITER is a POP_TOP that closes the exhausted iterator.
    # LOAD_GLOBAL spans two uops: _LOAD_GLOBAL pushes the value, _PUSH_NULL_CONDITIONAL pushes a NULL above it when
    # oparg&1 (the call form, so a following CALL sees callable=value, self_or_null=NULL). paal_load_global does the
    # globals->builtins lookup and hands back an owned PyObject* (or NULL on NameError) for the usual Steal path.
    'LOAD_GLOBAL': Recipe(
        semantic_uop='_LOAD_GLOBAL',
        also_uops=('_PUSH_NULL_CONDITIONAL',),
        body=(
            LeafCall(
                sym='paal_load_global',
                args=(
                    Tstate(),
                    Frame(),
                    Oparg(),
                ),
                out='obj',
                may_error=True,
            ),
            Steal(
                obj='obj',
                out='res',
            ),
            Null(
                out='null',
            ),
        ),
    ),

    # LOAD_ATTR. Classic form (oparg&1 == 0): owner.name via PyObject_GetAttr, pushing one value. Method-load form
    # (oparg&1 == 1, e.g. `obj.meth()`): CPython pushes (unbound_func, self) to skip the bound-method allocation; we
    # take the simpler equivalent - PyObject_GetAttr yields a *bound* method and we push a NULL self_or_null, so the
    # following CALL just calls the bound method directly. Same result, one allocation heavier. The NULL is a
    # conditional output stored only when oparg&1, so one recipe covers both forms.
    'LOAD_ATTR': Recipe(
        semantic_uop='_LOAD_ATTR',
        body=(
            AsObjectBorrow(
                ref='owner',
                out='owner_o',
            ),
            LeafCall(
                sym='paal_getattr',
                args=(
                    Tstate(),
                    Frame(),
                    Ref(
                        name='owner_o',
                    ),
                    Oparg(),
                ),
                out='attr_o',
                may_error=True,
            ),
            Steal(
                obj='attr_o',
                out='attr',
            ),
            Close(
                ref='owner',
            ),
            Null(
                out='self_or_null',
            ),
        ),
    ),

    # STORE_FAST_LOAD_FAST: store value1 into local[oparg>>4], then value2 = DUP(local[oparg&15]). Common in loops.
    # STORE_FAST_STORE_FAST: value1 (top) -> local[oparg>>4], value2 -> local[oparg&15]; close each previous value.
    # _TO_BOOL: err = PyObject_IsTrue(value); CLOSE(value); ERROR_IF(err < 0); res = err ? True : False.
    # paal_object_to_bool folds the IsTrue + <0 error into a PyObject* leaf (Py_True/Py_False immortal, NULL on error),
    # so the existing NULL-error + Steal machinery applies unchanged (mirrors BINARY_OP's shape).
    'TO_BOOL': Recipe(
        semantic_uop='_TO_BOOL',
        body=(
            AsObjectBorrow(
                ref='value',
                out='value_o',
            ),
            LeafCall(
                sym='paal_object_to_bool',
                args=(
                    Ref(
                        name='value_o',
                    ),
                ),
                out='res_o',
                may_error=True,
            ),
            Steal(
                obj='res_o',
                out='res',
            ),
            Close(
                ref='value',
            ),
        ),
    ),

    # _COMPARE_OP: res = RichCompare(left, right, oparg>>5), then if oparg&16 coerce to a bool. paal_rich_compare folds
    # the richcompare + oparg&16 coercion (oparg is per-instruction, not expressible in an oparg-agnostic recipe) into
    # one PyObject* leaf; the stackref ops stay as IR exactly like BINARY_OP.
    'COMPARE_OP': Recipe(
        semantic_uop='_COMPARE_OP',
        body=(
            AsObjectBorrow(
                ref='left',
                out='left_o',
            ),
            AsObjectBorrow(
                ref='right',
                out='right_o',
            ),
            LeafCall(
                sym='paal_rich_compare',
                args=(
                    Tstate(),
                    Ref(
                        name='left_o',
                    ),
                    Ref(
                        name='right_o',
                    ),
                    Oparg(),
                ),
                out='res_o',
                may_error=True,
            ),
            Steal(
                obj='res_o',
                out='res',
            ),
            Close(
                ref='left',
            ),
            Close(
                ref='right',
            ),
        ),
    ),

    # _POP_JUMP_IF_FALSE: cond is a bool singleton (immortal, DEAD not CLOSE); jump when it is Py_False.
    'POP_JUMP_IF_FALSE': Recipe(
        semantic_uop='_POP_JUMP_IF_FALSE',
        control='branch',
        branch_flag='flag',
        body=(
            IsFalse(
                ref='cond',
                out='flag',
            ),
        ),
    ),

    'POP_JUMP_IF_TRUE': Recipe(
        semantic_uop='_POP_JUMP_IF_TRUE',
        control='branch',
        branch_flag='flag',
        body=(
            IsTrue(
                ref='cond',
                out='flag',
            ),
        ),
    ),

    'JUMP_FORWARD': Recipe(
        semantic_uop='_JUMP_FORWARD',
        control='jump',
        body=(),
    ),

    # The JUMP_BACKWARD macro is _CHECK_PERIODIC + _JUMP_BACKWARD_NO_INTERRUPT. We validate the (empty) stack effect
    # against the latter and fold the former into paal_check_periodic: a may_error leaf on the backedge that services
    # signals/GIL/pending work, so jitted loops are interruptible (Ctrl-C escapes a hot loop) and report QSBR quiescent
    # states. On a pending exception the leaf returns NULL and the ordinary error exit unwinds.
    'JUMP_BACKWARD': Recipe(
        semantic_uop='_JUMP_BACKWARD_NO_INTERRUPT',
        control='jump',
        body=(
            LeafCall(
                sym='paal_check_periodic',
                args=(
                    Tstate(),
                ),
                out='periodic',
                may_error=True,
            ),
        ),
    ),

}
