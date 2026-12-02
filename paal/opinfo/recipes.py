"""
Hand-authored opcode recipe OVERRIDES: the opcode-semantics IR for the bytecodes the auto-recognizer (paal.opinfo
.recognizer) cannot derive from the pyops uop body and so falls back to here. The straight-line ops (LOAD_FAST,
BINARY_OP, GET_ITER, STORE_FAST, ...) are no longer hand-authored - the recognizer transcribes their DSL bodies. What
remains are the shapes it defers on: bespoke variable-arity / control-flow ops (CALL, FOR_ITER, BUILD_*, the jumps,
RETURN_VALUE), oparg-conditional pushes (LOAD_GLOBAL, LOAD_ATTR), and the int-error + bool-materialization "shim-fold"
family (TO_BOOL, COMPARE_OP, IS_OP, CONTAINS_OP, UNARY_NOT) plus LOAD_SMALL_INT's immortal-array load.

This module is build-time INPUT to the codegen - never imported at runtime. `_gen.SUPPORTED` lists every compiled op;
for each, `_gen` uses this override if present, else the recognizer. Both go through the same validation into the single
declarative runtime table `_op_infos.py`. Recipes reproduce an opcode's stack effect + value semantics, not its full DSL
body (specialization/quickening is ignored).
"""
from ..utils import dataclasses as dc
from .intrinsics import AsObjectBorrow
from .intrinsics import AsObjectSteal
from .intrinsics import BuildContainer
from .intrinsics import CallFunctionEx
from .intrinsics import CheckLocalBound
from .intrinsics import CleanupThrow
from .intrinsics import Close
from .intrinsics import CompareOp
from .intrinsics import DoCall
from .intrinsics import DoCallKw
from .intrinsics import Dup
from .intrinsics import EndAsyncFor
from .intrinsics import EndSend
from .intrinsics import ForIter
from .intrinsics import Frame
from .intrinsics import Intrinsic
from .intrinsics import IsFalse
from .intrinsics import IsNone
from .intrinsics import IsNotNone
from .intrinsics import IsTrue
from .intrinsics import LeafCall
from .intrinsics import LeafCallInt
from .intrinsics import LoadLocal
from .intrinsics import LoadSpecial
from .intrinsics import New
from .intrinsics import Null
from .intrinsics import Oparg
from .intrinsics import PushExcInfo
from .intrinsics import RaiseVarargs
from .intrinsics import Ref
from .intrinsics import Reraise
from .intrinsics import ReturnGenerator
from .intrinsics import Send
from .intrinsics import SetFunctionAttribute
from .intrinsics import Steal
from .intrinsics import StoreLocal
from .intrinsics import SwapOp
from .intrinsics import Tstate
from .intrinsics import UnpackSequence
from .intrinsics import WithExceptStart
from .intrinsics import XClose
from .intrinsics import YieldValue


##


@dc.dataclass(frozen=True, kw_only=True)
class Recipe:
    # the pyops uop whose stack effect/properties this recipe is validated against
    semantic_uop: str
    body: tuple[Intrinsic, ...]
    # for a hand-authored recipe, the fingerprint (opinfo.fingerprint) of the bytecodes.c definition it was last
    # reviewed against: _gen refuses to build when the DSL no longer matches, so a body change can't slip past a recipe
    # whose stack effect it leaves alone. Re-pin only after reviewing the recipe against the new definition.
    dsl_fingerprint: str = ''
    # how the op ends its block: 'next'|'return'|'jump'|'branch' (see OpInfo)
    control: str = 'next'
    # for control=='branch', the recipe-local word to jnz on
    branch_flag: str = ''
    # extra append-only uops whose pushes join the stack shape (LOAD_GLOBAL's null)
    also_uops: tuple[str, ...] = ()
    # explicit (inputs, outputs) net stack effect, each a tuple of size-1 slot names - for a composite op whose uops
    # split the effect across a consumed intermediate (POP_JUMP_IF_NONE), so no single uop has the net shape.
    stack: tuple[tuple[str, ...], tuple[str, ...]] | None = None


# Insertion order is preserved into the generated table (author-controlled, deterministic). Formatted to match the
# generated _op_infos.py: every field/element on its own line; empty () and no-arg nodes stay inline.
RECIPES: dict[str, Recipe] = {

    'LOAD_SMALL_INT': Recipe(
        semantic_uop='_LOAD_SMALL_INT',
        dsl_fingerprint='2eab5a0bc59d',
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
        dsl_fingerprint='fd6ee87313ea',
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

    # LOAD_FAST_CHECK: like LOAD_FAST, but first raise UnboundLocalError if the local is unbound (NULL). Emitted when a
    # local may not have been assigned on all paths (conditional binding, comprehension-cleared loop vars).
    'LOAD_FAST_CHECK': Recipe(
        semantic_uop='_LOAD_FAST_CHECK',
        dsl_fingerprint='2928b8551ba6',
        body=(
            CheckLocalBound(
                index=Oparg(),
            ),
            LoadLocal(
                index=Oparg(),
                out='value_s',
            ),
            Dup(
                ref='value_s',
                out='value',
            ),
        ),
    ),

    # DELETE_FAST: `del local`. Raise UnboundLocalError if already unbound, else clear the slot to NULL and release the
    # old value. Emitted e.g. to clear the bound exception at the end of an `except X as e:` block.
    'DELETE_FAST': Recipe(
        semantic_uop='_DELETE_FAST',
        dsl_fingerprint='3541dca89e6f',
        body=(
            CheckLocalBound(
                index=Oparg(),
            ),
            LoadLocal(
                index=Oparg(),
                out='tmp',
            ),
            Null(
                out='cleared',
            ),
            StoreLocal(
                index=Oparg(),
                ref='cleared',
            ),
            XClose(
                ref='tmp',
            ),
        ),
    ),

    'RETURN_VALUE': Recipe(
        semantic_uop='_RETURN_VALUE',
        dsl_fingerprint='2069b2b2ae22',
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
        dsl_fingerprint='d7da026cd314',
        body=(
            DoCall(
                out='res',
            ),
        ),
    ),

    # CALL_KW: like CALL but with a trailing kwnames tuple ([callable, self_or_null, args[oparg], kwnames] -- res).
    'CALL_KW': Recipe(
        semantic_uop='_DO_CALL_KW',
        dsl_fingerprint='fd42995fcd99',
        body=(
            DoCallKw(
                out='res',
            ),
        ),
    ),

    # CALL_FUNCTION_EX: f(*args, **kwargs). Fixed four-slot window [func, null, callargs, kwargs] (kwargs is a PUSH_NULL
    # when absent). CallFunctionEx marks the lowerer's bespoke path; _DO_CALL_FUNCTION_EX gives the (4 in -- 1 out) net.
    'CALL_FUNCTION_EX': Recipe(
        semantic_uop='_DO_CALL_FUNCTION_EX',
        dsl_fingerprint='d86e9a8bd4d9',
        body=(
            CallFunctionEx(
                out='result',
            ),
        ),
    ),

    # Container builds are variable-arity (values[oparg], or values[oparg*2] pairs for MAP); BuildContainer marks the
    # lowerer's bespoke path. Subscript reads (x[i]) need no recipe - they are BINARY_OP with the '[]' operator.
    'BUILD_LIST': Recipe(
        semantic_uop='_BUILD_LIST',
        dsl_fingerprint='90834dfbd5c1',
        body=(
            BuildContainer(
                out='list',
                shim='paal_build_list',
            ),
        ),
    ),

    'BUILD_TUPLE': Recipe(
        semantic_uop='_BUILD_TUPLE',
        dsl_fingerprint='561904acb515',
        body=(
            BuildContainer(
                out='tup',
                shim='paal_build_tuple',
            ),
        ),
    ),

    'BUILD_SET': Recipe(
        semantic_uop='_BUILD_SET',
        dsl_fingerprint='4519240f3210',
        body=(
            BuildContainer(
                out='set',
                shim='paal_build_set',
            ),
        ),
    ),

    'BUILD_MAP': Recipe(
        semantic_uop='_BUILD_MAP',
        dsl_fingerprint='e61b24605d62',
        body=(
            BuildContainer(
                out='map',
                shim='paal_build_map',
            ),
        ),
    ),

    # BUILD_SLICE(oparg): a[i:j] / a[i:j:k] -> slice(start, stop[, step]). Variable-arity args[oparg] window (oparg 2 or
    # 3), same bespoke path as the other BUILD_* ops; paal_build_slice_obj wraps PySlice_New.
    'BUILD_SLICE': Recipe(
        semantic_uop='_BUILD_SLICE',
        dsl_fingerprint='79942303eb72',
        body=(
            BuildContainer(
                out='slice',
                shim='paal_build_slice_obj',
            ),
        ),
    ),

    # --- closures (cell variables) ---
    # MAKE_CELL(oparg): wrap localsplus[oparg] in a fresh cell (may fail to allocate). No stack effect.
    'MAKE_CELL': Recipe(
        semantic_uop='_MAKE_CELL',
        dsl_fingerprint='693379d24d23',
        body=(
            LeafCallInt(
                sym='paal_make_cell',
                args=(
                    Frame(),
                    Oparg(),
                ),
                out='err',
                may_error=True,
            ),
        ),
    ),

    # COPY_FREE_VARS(oparg): copy the function's closure cells into the frame's free-variable slots. No stack effect.
    'COPY_FREE_VARS': Recipe(
        semantic_uop='_COPY_FREE_VARS',
        dsl_fingerprint='015b8d6d9622',
        body=(
            LeafCall(
                sym='paal_copy_free_vars',
                args=(
                    Frame(),
                    Oparg(),
                ),
                out=None,
            ),
        ),
    ),

    # LOAD_DEREF(oparg): read the cell at localsplus[oparg]. NameError if the cell is empty (unbound free variable).
    'LOAD_DEREF': Recipe(
        semantic_uop='_LOAD_DEREF',
        dsl_fingerprint='8eba7130dcac',
        body=(
            LeafCall(
                sym='paal_load_deref',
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
                out='value',
            ),
        ),
    ),

    # STORE_DEREF(oparg): set the cell at localsplus[oparg] to v. PyCell_Set increfs, so v is closed after.
    'STORE_DEREF': Recipe(
        semantic_uop='_STORE_DEREF',
        dsl_fingerprint='118ce7fde0fd',
        body=(
            AsObjectBorrow(
                ref='v',
                out='v_o',
            ),
            LeafCall(
                sym='paal_store_deref',
                args=(
                    Frame(),
                    Oparg(),
                    Ref(
                        name='v_o',
                    ),
                ),
                out=None,
            ),
            Close(
                ref='v',
            ),
        ),
    ),

    # MAKE_FUNCTION(codeobj -- func): build a function from a code object + the frame's globals.
    'MAKE_FUNCTION': Recipe(
        semantic_uop='_MAKE_FUNCTION',
        dsl_fingerprint='127696192158',
        body=(
            AsObjectBorrow(
                ref='codeobj_st',
                out='codeobj_o',
            ),
            LeafCall(
                sym='paal_make_function',
                args=(
                    Frame(),
                    Ref(
                        name='codeobj_o',
                    ),
                ),
                out='func_o',
                may_error=True,
            ),
            Steal(
                obj='func_o',
                out='func',
            ),
            Close(
                ref='codeobj_st',
            ),
        ),
    ),

    # SET_FUNCTION_ATTRIBUTE(oparg) (attr, func -- func): install attr into func's defaults/closure/annotations slot.
    'SET_FUNCTION_ATTRIBUTE': Recipe(
        semantic_uop='_SET_FUNCTION_ATTRIBUTE',
        dsl_fingerprint='c9df35dd252a',
        body=(
            SetFunctionAttribute(),
        ),
    ),

    # UNPACK_SEQUENCE(oparg): `a, b, c = seq`. UnpackSequence marks the lowerer's bespoke path (writes oparg slots).
    'UNPACK_SEQUENCE': Recipe(
        semantic_uop='_UNPACK_SEQUENCE',
        dsl_fingerprint='98bd493980c9',
        body=(
            UnpackSequence(),
        ),
    ),

    # BUILD_STRING: join oparg string pieces (f-string concatenation). Like the BUILD_* containers - an oparg-sized
    # value window joined by paal_build_string into one str.
    'BUILD_STRING': Recipe(
        semantic_uop='_BUILD_STRING',
        dsl_fingerprint='68494ba769af',
        body=(
            BuildContainer(
                out='str',
                shim='paal_build_string',
            ),
        ),
    ),

    # STORE_SUBSCR: container[sub] = v. Fixed three inputs, no output - a standard recipe.
    'STORE_SUBSCR': Recipe(
        semantic_uop='_STORE_SUBSCR',
        dsl_fingerprint='6ee668dc8a0d',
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

    # COPY(oparg): top = DUP(bottom), where bottom is oparg-deep (below a pass-through unused[oparg-1] window). The
    # generic lowering places `top` at the oparg-deep output slot; the window is stepped over untouched.
    'COPY': Recipe(
        semantic_uop='_COPY',
        dsl_fingerprint='33ce7c8cc3d4',
        body=(
            Dup(
                ref='bottom',
                out='top',
            ),
        ),
    ),

    # SWAP(oparg): exchange the top with the value oparg-deep below it. All slots are peek (stay on the stack); SwapOp
    # marks the lowerer's in-place two-slot memory swap - no value flows through the recipe and there is no refcount
    # effect, so the body is just the marker.
    'SWAP': Recipe(
        semantic_uop='_SWAP',
        dsl_fingerprint='3e869a477953',
        body=(
            SwapOp(),
        ),
    ),

    # LIST_APPEND(oparg): list.append(v). `list` is peeked oparg-deep (below unused[oparg-1]); v is on top and consumed.
    # PyList_Append borrows both and increfs v into the list, so we close v after (list stays on the stack). The DSL
    # uses the non-exported _PyList_AppendTakeRef (a header inline); PyList_Append is the exported borrow-equivalent.
    'LIST_APPEND': Recipe(
        semantic_uop='_LIST_APPEND',
        dsl_fingerprint='3f3a7f175975',
        body=(
            AsObjectBorrow(
                ref='list',
                out='list_o',
            ),
            AsObjectBorrow(
                ref='v',
                out='v_o',
            ),
            LeafCallInt(
                sym='PyList_Append',
                args=(
                    Ref(
                        name='list_o',
                    ),
                    Ref(
                        name='v_o',
                    ),
                ),
                out='err',
                may_error=True,
            ),
            Close(
                ref='v',
            ),
        ),
    ),

    # SET_ADD(oparg): set.add(v). Same shape as LIST_APPEND, but through a shim: the DSL type-checks the operand before
    # its _PySet_AddTakeRef (gh-154902 - a module's __conditional_annotations__ can be rebound to anything), and
    # paal_set_add folds that check into PySet_Add, the exported borrow-equivalent (returns 0/-1, so the <0 error test
    # applies).
    'SET_ADD': Recipe(
        semantic_uop='_SET_ADD',
        dsl_fingerprint='2054e8d35e9e',
        body=(
            AsObjectBorrow(
                ref='set',
                out='set_o',
            ),
            AsObjectBorrow(
                ref='v',
                out='v_o',
            ),
            LeafCallInt(
                sym='paal_set_add',
                args=(
                    Ref(
                        name='set_o',
                    ),
                    Ref(
                        name='v_o',
                    ),
                ),
                out='err',
                may_error=True,
            ),
            Close(
                ref='v',
            ),
        ),
    ),

    # MAP_ADD(oparg): dict[key] = value. dict_st is peeked oparg-deep; key and value are on top and consumed.
    # PyDict_SetItem borrows all three and increfs key/value in, so we close key and value after (the DSL uses the
    # exported-but-stealing _PyDict_SetItem_Take2; PyDict_SetItem is the borrow-equivalent).
    'MAP_ADD': Recipe(
        semantic_uop='_MAP_ADD',
        dsl_fingerprint='f031c8df5524',
        body=(
            AsObjectBorrow(
                ref='dict_st',
                out='dict_o',
            ),
            AsObjectBorrow(
                ref='key',
                out='key_o',
            ),
            AsObjectBorrow(
                ref='value',
                out='value_o',
            ),
            LeafCallInt(
                sym='PyDict_SetItem',
                args=(
                    Ref(
                        name='dict_o',
                    ),
                    Ref(
                        name='key_o',
                    ),
                    Ref(
                        name='value_o',
                    ),
                ),
                out='err',
                may_error=True,
            ),
            Close(
                ref='key',
            ),
            Close(
                ref='value',
            ),
        ),
    ),

    # Container spreads: LIST_EXTEND/SET_UPDATE/DICT_UPDATE all share LIST_APPEND's shape (an oparg-deep target
    # container, peeked; the iterable/mapping on top, consumed). Each shim updates the target in place and returns 0/-1,
    # folding in ceval's exact error-message rewrite; the recipe closes the consumed top on success (teardown closes it
    # on the error exit). Named single-slot inputs across the `unused[oparg-1]` window are loaded at their correct
    # oparg-deep localsplus offsets by the generic lowering walk.
    'LIST_EXTEND': Recipe(
        semantic_uop='_LIST_EXTEND',
        dsl_fingerprint='a560c98693b8',
        body=(
            AsObjectBorrow(
                ref='list_st',
                out='list_o',
            ),
            AsObjectBorrow(
                ref='iterable_st',
                out='iterable_o',
            ),
            LeafCallInt(
                sym='paal_list_extend',
                args=(
                    Tstate(),
                    Ref(
                        name='list_o',
                    ),
                    Ref(
                        name='iterable_o',
                    ),
                ),
                out='err',
                may_error=True,
            ),
            Close(
                ref='iterable_st',
            ),
        ),
    ),

    'SET_UPDATE': Recipe(
        semantic_uop='_SET_UPDATE',
        dsl_fingerprint='0c3d834c5454',
        body=(
            AsObjectBorrow(
                ref='set',
                out='set_o',
            ),
            AsObjectBorrow(
                ref='iterable',
                out='iterable_o',
            ),
            LeafCallInt(
                sym='_PySet_Update',
                args=(
                    Ref(
                        name='set_o',
                    ),
                    Ref(
                        name='iterable_o',
                    ),
                ),
                out='err',
                may_error=True,
            ),
            Close(
                ref='iterable',
            ),
        ),
    ),

    'DICT_UPDATE': Recipe(
        semantic_uop='_DICT_UPDATE',
        dsl_fingerprint='c3425207ee47',
        body=(
            AsObjectBorrow(
                ref='dict',
                out='dict_o',
            ),
            AsObjectBorrow(
                ref='update',
                out='update_o',
            ),
            LeafCallInt(
                sym='paal_dict_update',
                args=(
                    Tstate(),
                    Ref(
                        name='dict_o',
                    ),
                    Ref(
                        name='update_o',
                    ),
                ),
                out='err',
                may_error=True,
            ),
            Close(
                ref='update',
            ),
        ),
    ),

    # DICT_MERGE(**kwargs): the merge at a call site, forbidding duplicate keys. Same peeked-target/consumed-top shape,
    # but the target `dict` sits under a deeper window ([callable, unused, unused, dict, unused[oparg-1], update]);
    # `callable` is peeked too (for the error message). paal_dict_merge folds in _PyEval_FormatKwargsError.
    'DICT_MERGE': Recipe(
        semantic_uop='_DICT_MERGE',
        dsl_fingerprint='2989c40f574d',
        body=(
            AsObjectBorrow(
                ref='callable',
                out='callable_o',
            ),
            AsObjectBorrow(
                ref='dict',
                out='dict_o',
            ),
            AsObjectBorrow(
                ref='update',
                out='update_o',
            ),
            LeafCallInt(
                sym='paal_dict_merge',
                args=(
                    Tstate(),
                    Ref(
                        name='callable_o',
                    ),
                    Ref(
                        name='dict_o',
                    ),
                    Ref(
                        name='update_o',
                    ),
                ),
                out='err',
                may_error=True,
            ),
            Close(
                ref='update',
            ),
        ),
    ),

    # POP_JUMP_IF_NONE / POP_JUMP_IF_NOT_NONE: `if x is None`. Composite (_IS_NONE + _POP_JUMP_IF_TRUE), so the net
    # (value --) stack is stated explicitly. The value is closed (safe: None is immortal, close is a no-op).
    'POP_JUMP_IF_NONE': Recipe(
        semantic_uop='_IS_NONE',
        dsl_fingerprint='4ae60f4c233c',
        stack=(('value',), ()),
        control='branch',
        branch_flag='flag',
        body=(
            IsNone(
                ref='value',
                out='flag',
            ),
            Close(
                ref='value',
            ),
        ),
    ),

    'POP_JUMP_IF_NOT_NONE': Recipe(
        semantic_uop='_IS_NONE',
        dsl_fingerprint='1ef4e635a282',
        stack=(('value',), ()),
        control='branch',
        branch_flag='flag',
        body=(
            IsNotNone(
                ref='value',
                out='flag',
            ),
            Close(
                ref='value',
            ),
        ),
    ),

    # FORMAT_SIMPLE: the f-string `{x}` conversion (str fast-path, else format()). CONVERT_VALUE: the `!s`/`!r`/`!a`
    # conversion by oparg. Both borrow the value, call a shim (owned/NULL), steal the result, close the value.
    'FORMAT_SIMPLE': Recipe(
        semantic_uop='_FORMAT_SIMPLE',
        dsl_fingerprint='8299ec78a148',
        body=(
            AsObjectBorrow(
                ref='value',
                out='value_o',
            ),
            LeafCall(
                sym='paal_format_simple',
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

    'CONVERT_VALUE': Recipe(
        semantic_uop='_CONVERT_VALUE',
        dsl_fingerprint='3ef178bfec7f',
        body=(
            AsObjectBorrow(
                ref='value',
                out='value_o',
            ),
            LeafCall(
                sym='paal_convert_value',
                args=(
                    Oparg(),
                    Ref(
                        name='value_o',
                    ),
                ),
                out='result_o',
                may_error=True,
            ),
            Steal(
                obj='result_o',
                out='result',
            ),
            Close(
                ref='value',
            ),
        ),
    ),

    # LOAD_COMMON_CONSTANT: a per-interpreter common constant (AssertionError / NotImplementedError) by index - what
    # `assert` loads to raise. Immortal, so New is a no-op incref.
    'LOAD_COMMON_CONSTANT': Recipe(
        semantic_uop='_LOAD_COMMON_CONSTANT',
        dsl_fingerprint='feced7f6bbbe',
        body=(
            LeafCall(
                sym='paal_common_constant',
                args=(
                    Tstate(),
                    Oparg(),
                ),
                out='obj',
            ),
            New(
                obj='obj',
                out='value',
            ),
        ),
    ),

    # STORE_GLOBAL: globals()[name] = v. paal_store_global does the co_names lookup + PyDict_SetItem (0/-1).
    'STORE_GLOBAL': Recipe(
        semantic_uop='_STORE_GLOBAL',
        dsl_fingerprint='d4fbfcdb6a35',
        body=(
            AsObjectBorrow(
                ref='v',
                out='v_o',
            ),
            LeafCallInt(
                sym='paal_store_global',
                args=(
                    Frame(),
                    Oparg(),
                    Ref(
                        name='v_o',
                    ),
                ),
                out='err',
                may_error=True,
            ),
            Close(
                ref='v',
            ),
        ),
    ),

    # Class-body / module-scope name resolution against f_locals (a real mapping, not fast localsplus). Each shim folds
    # the corresponding ceval body (f_locals -> globals -> builtins, with the mapping/dict-exact split and NameError).

    # LOAD_NAME ( -- v): resolve a bare name in class-body/module scope.
    'LOAD_NAME': Recipe(
        semantic_uop='_LOAD_NAME',
        dsl_fingerprint='6758bf284c47',
        body=(
            LeafCall(
                sym='paal_load_name',
                args=(Tstate(), Frame(), Oparg()),
                out='v_o',
                may_error=True,
            ),
            Steal(obj='v_o', out='v'),
        ),
    ),

    # STORE_NAME (v -- ): bind a name in f_locals.
    'STORE_NAME': Recipe(
        semantic_uop='_STORE_NAME',
        dsl_fingerprint='30a2460f412e',
        body=(
            AsObjectBorrow(ref='v', out='v_o'),
            LeafCallInt(
                sym='paal_store_name',
                args=(Tstate(), Frame(), Oparg(), Ref(name='v_o')),
                out='err',
                may_error=True,
            ),
            Close(ref='v'),
        ),
    ),

    # DELETE_NAME ( -- ): unbind a name in f_locals (NameError if absent).
    'DELETE_NAME': Recipe(
        semantic_uop='_DELETE_NAME',
        dsl_fingerprint='4346183e4f2e',
        body=(
            LeafCallInt(
                sym='paal_delete_name',
                args=(Tstate(), Frame(), Oparg()),
                out='err',
                may_error=True,
            ),
        ),
    ),

    # LOAD_LOCALS ( -- locals): push the frame's locals mapping.
    'LOAD_LOCALS': Recipe(
        semantic_uop='_LOAD_LOCALS',
        dsl_fingerprint='6c4321b5e688',
        body=(
            LeafCall(
                sym='paal_load_locals',
                args=(Tstate(), Frame()),
                out='l_o',
                may_error=True,
            ),
            Steal(obj='l_o', out='locals'),
        ),
    ),

    # LOAD_FROM_DICT_OR_GLOBALS (mod_or_class_dict -- v): class-body name resolution - the mapping, then globals.
    'LOAD_FROM_DICT_OR_GLOBALS': Recipe(
        semantic_uop='_LOAD_FROM_DICT_OR_GLOBALS',
        dsl_fingerprint='f98ff248b474',
        body=(
            AsObjectBorrow(ref='mod_or_class_dict', out='mapping_o'),
            LeafCall(
                sym='paal_load_from_dict_or_globals',
                args=(Tstate(), Frame(), Oparg(), Ref(name='mapping_o')),
                out='v_o',
                may_error=True,
            ),
            Steal(obj='v_o', out='v'),
            Close(ref='mod_or_class_dict'),
        ),
    ),

    # LOAD_FROM_DICT_OR_DEREF (class_dict_st -- value): class-body free-var resolution - the class dict, then the cell.
    'LOAD_FROM_DICT_OR_DEREF': Recipe(
        semantic_uop='_LOAD_FROM_DICT_OR_DEREF',
        dsl_fingerprint='48d2cb67de2e',
        body=(
            AsObjectBorrow(ref='class_dict_st', out='class_dict_o'),
            LeafCall(
                sym='paal_load_from_dict_or_deref',
                args=(Tstate(), Frame(), Oparg(), Ref(name='class_dict_o')),
                out='value_o',
                may_error=True,
            ),
            Steal(obj='value_o', out='value'),
            Close(ref='class_dict_st'),
        ),
    ),

    # LOAD_SUPER_ATTR (global_super, class, self -- attr [, null if oparg&1]): super().attr / super().method(). Same
    # shape as LOAD_GLOBAL - a core leaf plus the _PUSH_NULL_CONDITIONAL null for the LOAD_METHOD (oparg&1) form (the
    # attr is then an already-bound method, so the pushed marker is a plain NULL). paal_load_super_attr builds the super
    # object and reads co_names[oparg>>2]; the three inputs are consumed (closed on success / teardown on error).
    'LOAD_SUPER_ATTR': Recipe(
        semantic_uop='_LOAD_SUPER_ATTR',
        dsl_fingerprint='6418b91d6624',
        also_uops=('_PUSH_NULL_CONDITIONAL',),
        body=(
            AsObjectBorrow(
                ref='global_super_st',
                out='super_o',
            ),
            AsObjectBorrow(
                ref='class_st',
                out='class_o',
            ),
            AsObjectBorrow(
                ref='self_st',
                out='self_o',
            ),
            LeafCall(
                sym='paal_load_super_attr',
                args=(
                    Tstate(),
                    Frame(),
                    Oparg(),
                    Ref(
                        name='super_o',
                    ),
                    Ref(
                        name='class_o',
                    ),
                    Ref(
                        name='self_o',
                    ),
                ),
                out='attr_o',
                may_error=True,
            ),
            Steal(
                obj='attr_o',
                out='attr',
            ),
            Null(
                out='null',
            ),
            Close(
                ref='global_super_st',
            ),
            Close(
                ref='class_st',
            ),
            Close(
                ref='self_st',
            ),
        ),
    ),

    # IMPORT_NAME (level, fromlist -- res): the `import x` / `from x import ...` machinery. paal_import_name reads the
    # module name from co_names[oparg] and runs __import__ with the fromlist and level; both inputs are consumed.
    'IMPORT_NAME': Recipe(
        semantic_uop='_IMPORT_NAME',
        dsl_fingerprint='130fca0f6072',
        body=(
            AsObjectBorrow(
                ref='fromlist',
                out='fromlist_o',
            ),
            AsObjectBorrow(
                ref='level',
                out='level_o',
            ),
            LeafCall(
                sym='paal_import_name',
                args=(
                    Tstate(),
                    Frame(),
                    Oparg(),
                    Ref(
                        name='fromlist_o',
                    ),
                    Ref(
                        name='level_o',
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
                ref='level',
            ),
            Close(
                ref='fromlist',
            ),
        ),
    ),

    # IMPORT_FROM (from -- from, res): `from module import name`. The module stays on the stack (peeked); res is the
    # pulled attribute, pushed above it. paal_import_from reads the attribute name from co_names[oparg].
    'IMPORT_FROM': Recipe(
        semantic_uop='_IMPORT_FROM',
        dsl_fingerprint='6b821b4730af',
        body=(
            AsObjectBorrow(
                ref='from',
                out='from_o',
            ),
            LeafCall(
                sym='paal_import_from',
                args=(
                    Tstate(),
                    Frame(),
                    Oparg(),
                    Ref(
                        name='from_o',
                    ),
                ),
                out='res_o',
                may_error=True,
            ),
            Steal(
                obj='res_o',
                out='res',
            ),
        ),
    ),

    # BINARY_SLICE: container[start:stop]. paal_binary_slice builds the slice, subscripts, drops it (owned res / NULL).
    'BINARY_SLICE': Recipe(
        semantic_uop='_BINARY_SLICE',
        dsl_fingerprint='eb3844d6f71f',
        body=(
            AsObjectBorrow(
                ref='container',
                out='container_o',
            ),
            AsObjectBorrow(
                ref='start',
                out='start_o',
            ),
            AsObjectBorrow(
                ref='stop',
                out='stop_o',
            ),
            LeafCall(
                sym='paal_binary_slice',
                args=(
                    Ref(
                        name='container_o',
                    ),
                    Ref(
                        name='start_o',
                    ),
                    Ref(
                        name='stop_o',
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
                ref='container',
            ),
            Close(
                ref='start',
            ),
            Close(
                ref='stop',
            ),
        ),
    ),

    # STORE_SLICE: container[start:stop] = v. paal_store_slice builds the slice + PyObject_SetItem (0/-1).
    'STORE_SLICE': Recipe(
        semantic_uop='_STORE_SLICE',
        dsl_fingerprint='e6743f2190a5',
        body=(
            AsObjectBorrow(
                ref='container',
                out='container_o',
            ),
            AsObjectBorrow(
                ref='start',
                out='start_o',
            ),
            AsObjectBorrow(
                ref='stop',
                out='stop_o',
            ),
            AsObjectBorrow(
                ref='v',
                out='v_o',
            ),
            LeafCallInt(
                sym='paal_store_slice',
                args=(
                    Ref(
                        name='container_o',
                    ),
                    Ref(
                        name='start_o',
                    ),
                    Ref(
                        name='stop_o',
                    ),
                    Ref(
                        name='v_o',
                    ),
                ),
                out='err',
                may_error=True,
            ),
            Close(
                ref='v',
            ),
            Close(
                ref='container',
            ),
            Close(
                ref='start',
            ),
            Close(
                ref='stop',
            ),
        ),
    ),

    # CALL_INTRINSIC_1: dispatch to a unary intrinsic (UNARY_POSITIVE, import-star, typevar, ...) by oparg.
    'CALL_INTRINSIC_1': Recipe(
        semantic_uop='_CALL_INTRINSIC_1',
        dsl_fingerprint='b9b2bea93c41',
        body=(
            AsObjectBorrow(
                ref='value',
                out='value_o',
            ),
            LeafCall(
                sym='paal_call_intrinsic_1',
                args=(
                    Tstate(),
                    Oparg(),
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

    # FOR_ITER (iter -- iter, next): iter stays (pass-through output); ForIter marks the bespoke branch that pushes
    # `next` and falls through on success, jumps to the loop exit on exhaustion, or to the error exit on a real error.
    'FOR_ITER': Recipe(
        semantic_uop='_FOR_ITER',
        dsl_fingerprint='cef28a09066b',
        control='for_iter',
        body=(
            ForIter(
                out='next',
            ),
        ),
    ),

    # END_FOR closes the leftover value. In a plain loop it is dead code (FOR_ITER's exhausted jump skips it), but it is
    # still decoded, so it needs a recipe. POP_ITER is a POP_TOP that closes the exhausted iterator. LOAD_GLOBAL spans
    # two uops: _LOAD_GLOBAL pushes the value, _PUSH_NULL_CONDITIONAL pushes a NULL above it when oparg&1 (the call
    # form, so a following CALL sees callable=value, self_or_null=NULL). paal_load_global does the globals->builtins
    # lookup and hands back an owned PyObject* (or NULL on NameError) for the usual Steal path.
    'LOAD_GLOBAL': Recipe(
        semantic_uop='_LOAD_GLOBAL',
        dsl_fingerprint='e93963d0a241',
        also_uops=('_PUSH_NULL_CONDITIONAL',),
        body=(
            # paal_load_global returns the value's stackref itself (0 on error): pushing it keeps a deferred
            # reference tagged, so a global function load touches no refcount (docs/38).
            LeafCall(
                sym='paal_load_global',
                args=(
                    Tstate(),
                    Frame(),
                    Oparg(),
                ),
                out='res',
                may_error=True,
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
        dsl_fingerprint='fe0347f14fa4',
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

    # TO_BOOL / CONTAINS_OP / IS_OP are now recognizer-derived: PyObject_IsTrue / PySequence_Contains / Py_Is-identity
    # are reached directly (LeafCallInt / Identity) and BoolFromInt materializes the immortal bool - no per-op C shim.
    # _COMPARE_OP: res = RichCompare(left, right, oparg>>5), then if oparg&16 coerce to a bool. Bespoke because oparg&16
    # is a compile-time branch and the coerce path raw-Py_DECREFs the result; the lowerer calls PyObject_RichCompare /
    # PyObject_IsTrue / Py_DecRef directly (paal.symbols), emitting only the taken arm - no paal_rich_compare shim.
    'COMPARE_OP': Recipe(
        semantic_uop='_COMPARE_OP',
        dsl_fingerprint='adf153238ffe',
        body=(
            CompareOp(
                out='res',
            ),
        ),
    ),

    # _POP_JUMP_IF_FALSE: cond is a bool singleton (immortal, DEAD not CLOSE); jump when it is Py_False.
    'POP_JUMP_IF_FALSE': Recipe(
        semantic_uop='_POP_JUMP_IF_FALSE',
        dsl_fingerprint='1319819e66ed',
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
        dsl_fingerprint='8dc12386f374',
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
        dsl_fingerprint='c5fc4e3c2e93',
        control='jump',
        body=(),
    ),

    # JUMP_BACKWARD_NO_INTERRUPT is _JUMP_BACKWARD_NO_INTERRUPT bare - the deliberately *non*-interrupting backedge
    # (async-generator finalization, some comprehension loops) where servicing signals/GIL would be wrong. So unlike
    # JUMP_BACKWARD it folds in no paal_check_periodic: an empty-body unconditional jump, same as JUMP_FORWARD.
    'JUMP_BACKWARD_NO_INTERRUPT': Recipe(
        semantic_uop='_JUMP_BACKWARD_NO_INTERRUPT',
        dsl_fingerprint='6a4b3b869218',
        control='jump',
        body=(),
    ),

    # The JUMP_BACKWARD macro is _CHECK_PERIODIC + _JUMP_BACKWARD_NO_INTERRUPT. We validate the (empty) stack effect
    # against the latter and fold the former into paal_check_periodic: a may_error leaf on the backedge that services
    # signals/GIL/pending work, so jitted loops are interruptible (Ctrl-C escapes a hot loop) and report QSBR quiescent
    # states. On a pending exception the leaf returns NULL and the ordinary error exit unwinds.
    'JUMP_BACKWARD': Recipe(
        semantic_uop='_JUMP_BACKWARD_NO_INTERRUPT',
        dsl_fingerprint='8dc0164d1a14',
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

    # PUSH_EXC_INFO(exc -- prev_exc, new_exc): the except handler's entry. Installs `exc` as the current handled
    # exception and pushes the previous one below it. PushExcInfo marks the lowerer's bespoke path (paal_push_exc_info
    # does the tstate->exc_info swap; the incoming exception is moved up a slot as new_exc).
    'PUSH_EXC_INFO': Recipe(
        semantic_uop='_PUSH_EXC_INFO',
        dsl_fingerprint='73e1b4aed00f',
        body=(
            PushExcInfo(),
        ),
    ),

    # CHECK_EXC_MATCH(left[peek], right -- left, b): does the raised exception `left` match the except type `right`?
    # paal_check_exc_match folds the type-validity check + PyErr_GivenExceptionMatches into one leaf (immortal bool /
    # NULL). left stays on the stack (peeked); right is consumed.
    'CHECK_EXC_MATCH': Recipe(
        semantic_uop='_CHECK_EXC_MATCH',
        dsl_fingerprint='48aaee4a5dea',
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
                sym='paal_check_exc_match',
                args=(
                    Tstate(),
                    Ref(
                        name='left_o',
                    ),
                    Ref(
                        name='right_o',
                    ),
                ),
                out='b_o',
                may_error=True,
            ),
            Steal(
                obj='b_o',
                out='b',
            ),
            Close(
                ref='right',
            ),
        ),
    ),

    # POP_EXCEPT(exc_value -- ): restore the previous handled exception into tstate->exc_info. exc_value is stolen into
    # the shim (None -> cleared). paal_pop_except does the interpreter-internal swap.
    'POP_EXCEPT': Recipe(
        semantic_uop='_POP_EXCEPT',
        dsl_fingerprint='4cd2965f45ba',
        body=(
            AsObjectSteal(
                ref='exc_value',
                out='exc_o',
            ),
            LeafCall(
                sym='paal_pop_except',
                args=(
                    Tstate(),
                    Ref(
                        name='exc_o',
                    ),
                ),
                out=None,
            ),
        ),
    ),

    # RAISE_VARARGS(oparg): the `raise` statement (oparg 0/1/2 = bare / raise exc / raise exc from cause). RaiseVarargs
    # marks the lowerer's bespoke terminator: steal the operands, call paal_raise (which sets the exception), then
    # unwind at this instruction's exception dest.
    'RAISE_VARARGS': Recipe(
        semantic_uop='_RAISE_VARARGS',
        dsl_fingerprint='736faf779b7c',
        control='raise',
        body=(
            RaiseVarargs(),
        ),
    ),

    # RERAISE(oparg): pop the exception and re-raise it (comprehension/try cleanup handlers). Reraise marks the
    # lowerer's bespoke terminator - it sets tstate's raised exception from the stack top, then re-enters unwinding at
    # this instruction's exception dest (an enclosing handler if protected, else the frame exit). oparg==1 first
    # restores the faulting instr_ptr from the saved lasti below the exception; oparg==2 is not modelled.
    # LOAD_SPECIAL(self -- method, self_or_null): `with`'s __enter__ / __exit__ lookup, the _INSERT_NULL +
    # _LOAD_SPECIAL macro. Bespoke lowering (LoadSpecial): self moves up a slot over a NULL, then paal_load_special
    # resolves the special method in place, as ceval. The net stack shape is stated explicitly (the uops split it via a
    # size-2 window).
    'LOAD_SPECIAL': Recipe(
        semantic_uop='_LOAD_SPECIAL',
        dsl_fingerprint='8788d2c89ad1',
        stack=(('self',), ('method', 'self_or_null')),
        body=(
            LoadSpecial(),
        ),
    ),

    # WITH_EXCEPT_START(exit_func, exit_self, lasti, prev, val -- exit_func, exit_self, lasti, prev, val, res): call
    # __exit__ for the exception a `with` body raised. Bespoke lowering (WithExceptStart, paal_with_except_start).
    'WITH_EXCEPT_START': Recipe(
        semantic_uop='_WITH_EXCEPT_START',
        dsl_fingerprint='bc5772b35e0e',
        body=(
            WithExceptStart(),
        ),
    ),

    'RERAISE': Recipe(
        semantic_uop='_RERAISE',
        dsl_fingerprint='c99a441496f5',
        control='reraise',
        body=(
            Reraise(),
        ),
    ),

    # YIELD_VALUE(retval -- value) and RETURN_GENERATOR(-- res): where a generator's frame leaves the native code
    # (docs/61). YieldValue marks the lowerer's bespoke terminator - the frame is left as ceval's YIELD_VALUE leaves
    # it and the value returned to the runtime, which finishes the suspension; ReturnGenerator is the interpreter's.
    # YIELD_VALUE's oparg 1 is a `yield from`'s: the same, the generator's state saying so.
    'YIELD_VALUE': Recipe(
        semantic_uop='_YIELD_VALUE',
        dsl_fingerprint='5b3230c67369',
        control='yield',
        body=(
            YieldValue(),
        ),
    ),

    'RETURN_GENERATOR': Recipe(
        semantic_uop='_RETURN_GENERATOR',
        dsl_fingerprint='0ff1934f179f',
        control='yield',
        body=(
            ReturnGenerator(),
        ),
    ),

    # `yield from` (docs/61). GET_YIELD_FROM_ITER(iterable -- iter): a generator is its own iterator, anything else
    # is iterated (PyObject_GetIter); a coroutine object is itself too, in a coroutine - and a TypeError in a
    # generator that is not one. paal_get_yield_from_iter returns a new reference either way (NULL: the iterable
    # still on the stack, as ceval's ERROR_NO_POP). SEND and CLEANUP_THROW are the lowerer's (Send, CleanupThrow).
    'GET_YIELD_FROM_ITER': Recipe(
        semantic_uop='_GET_YIELD_FROM_ITER',
        dsl_fingerprint='8e5ee8e1112c',
        body=(
            AsObjectBorrow(
                ref='iterable',
                out='iterable_o',
            ),
            LeafCall(
                sym='paal_get_yield_from_iter',
                args=(
                    Frame(),
                    Ref(
                        name='iterable_o',
                    ),
                ),
                out='iter_o',
                may_error=True,
            ),
            Close(
                ref='iterable',
            ),
            Steal(
                obj='iter_o',
                out='iter',
            ),
        ),
    ),

    'SEND': Recipe(
        semantic_uop='_SEND',
        dsl_fingerprint='725738a42fa0',
        control='send',
        body=(
            Send(),
        ),
    ),

    'END_SEND': Recipe(
        semantic_uop='_END_SEND',
        dsl_fingerprint='63a34967067a',
        body=(
            EndSend(),
        ),
    ),

    # `await` and `async for` (docs/61): the awaitable of a value (_PyEval_GetAwaitable; oparg says which `async
    # with` method it came from, for the error message), an object's async iterator, that iterator's next awaitable
    # (_PyEval_GetANext) - each a new reference or NULL. ceval closes GET_AWAITABLE's and GET_AITER's operand before
    # it looks at the result; here an error leaves it for the unwinding to close: once either way.
    'GET_AWAITABLE': Recipe(
        semantic_uop='_GET_AWAITABLE',
        dsl_fingerprint='e833ec73a056',
        body=(
            AsObjectBorrow(
                ref='iterable',
                out='iterable_o',
            ),
            LeafCall(
                sym='paal_get_awaitable',
                args=(
                    Ref(
                        name='iterable_o',
                    ),
                    Oparg(),
                ),
                out='iter_o',
                may_error=True,
            ),
            Close(
                ref='iterable',
            ),
            Steal(
                obj='iter_o',
                out='iter',
            ),
        ),
    ),

    'GET_AITER': Recipe(
        semantic_uop='_GET_AITER',
        dsl_fingerprint='1d4bd5a203fa',
        body=(
            AsObjectBorrow(
                ref='obj',
                out='obj_o',
            ),
            LeafCall(
                sym='paal_get_aiter',
                args=(
                    Ref(
                        name='obj_o',
                    ),
                ),
                out='iter_o',
                may_error=True,
            ),
            Close(
                ref='obj',
            ),
            Steal(
                obj='iter_o',
                out='iter',
            ),
        ),
    ),

    'GET_ANEXT': Recipe(
        semantic_uop='_GET_ANEXT',
        dsl_fingerprint='ad7891df7860',
        body=(
            AsObjectBorrow(
                ref='aiter',
                out='aiter_o',
            ),
            LeafCall(
                sym='paal_get_anext',
                args=(
                    Ref(
                        name='aiter_o',
                    ),
                ),
                out='awaitable_o',
                may_error=True,
            ),
            Steal(
                obj='awaitable_o',
                out='awaitable',
            ),
        ),
    ),

    'END_ASYNC_FOR': Recipe(
        semantic_uop='_END_ASYNC_FOR',
        dsl_fingerprint='5723ae876338',
        body=(
            EndAsyncFor(),
        ),
    ),

    'CLEANUP_THROW': Recipe(
        semantic_uop='_CLEANUP_THROW',
        dsl_fingerprint='0aead77b31c0',
        body=(
            CleanupThrow(),
        ),
    ),

}
