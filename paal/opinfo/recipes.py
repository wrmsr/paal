"""
Hand-authored opcode recipes for the v1 handful: the opcode-semantics IR for each supported bytecode, written against
the names in the DSL stack effect. This module is build-time INPUT to the codegen (paal.opinfo._gen) - it is never
imported at runtime; the codegen merges these recipes with facts pulled from pyops and validates them against the DSL,
emitting the single declarative runtime table `_op_infos.py`.

We deliberately ignore CPython's specialization/quickening: e.g. BINARY_OP lowers from the generic `_BINARY_OP` uop
(not the `_SPECIALIZE_BINARY_OP` guard), and LOAD_CONST drops the inline specialization writeback. A recipe need only
reproduce the opcode's stack effect + value semantics, not its full DSL body.

RESUME is not here: v1 skips it in the front-end (its eval-breaker/instrumentation work is deferred; we refuse
instrumented code outright).
"""
import dataclasses as dc

from .intrinsics import AsObjectBorrow
from .intrinsics import AsObjectSteal
from .intrinsics import Borrow
from .intrinsics import Close
from .intrinsics import Dup
from .intrinsics import Frame
from .intrinsics import Intrinsic
from .intrinsics import LeafCall
from .intrinsics import LeafCallTable
from .intrinsics import LoadLocal
from .intrinsics import New
from .intrinsics import Oparg
from .intrinsics import OpargHi
from .intrinsics import OpargLo
from .intrinsics import Ref
from .intrinsics import Steal


##


@dc.dataclass(frozen=True, kw_only=True)
class Recipe:
    semantic_uop: str               # the pyops uop whose stack effect/properties this recipe is validated against
    body: tuple[Intrinsic, ...]
    terminator: bool = False        # lowered as a control terminator (RETURN_VALUE), not pushed


# Insertion order is preserved into the generated table (author-controlled, deterministic). Formatted to match the
# generated _op_infos.py: every field/element on its own line; empty () and no-arg nodes stay inline.
RECIPES: dict[str, Recipe] = {

    'LOAD_FAST': Recipe(
        semantic_uop='_LOAD_FAST',
        body=(
            LoadLocal(
                index=Oparg(),
                out='local',
            ),
            Dup(
                ref='local',
                out='value',
            ),
        ),
    ),

    'LOAD_FAST_BORROW': Recipe(
        semantic_uop='_LOAD_FAST_BORROW',
        body=(
            LoadLocal(
                index=Oparg(),
                out='local',
            ),
            Borrow(
                ref='local',
                out='value',
            ),
        ),
    ),

    'LOAD_FAST_BORROW_LOAD_FAST_BORROW': Recipe(
        semantic_uop='_LOAD_FAST_BORROW_LOAD_FAST_BORROW',
        body=(
            LoadLocal(
                index=OpargHi(),
                out='local1',
            ),
            Borrow(
                ref='local1',
                out='value1',
            ),
            LoadLocal(
                index=OpargLo(),
                out='local2',
            ),
            Borrow(
                ref='local2',
                out='value2',
            ),
        ),
    ),

    'LOAD_CONST': Recipe(
        semantic_uop='_LOAD_CONST',
        body=(
            LeafCall(
                sym='paal_frame_const',
                args=(
                    Frame(),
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

    'BINARY_OP': Recipe(
        semantic_uop='_BINARY_OP',
        body=(
            AsObjectBorrow(
                ref='lhs',
                out='lhs_o',
            ),
            AsObjectBorrow(
                ref='rhs',
                out='rhs_o',
            ),
            LeafCallTable(
                table='_PyEval_BinaryOps',
                index=Oparg(),
                args=(
                    Ref(
                        name='lhs_o',
                    ),
                    Ref(
                        name='rhs_o',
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
                ref='lhs',
            ),
            Close(
                ref='rhs',
            ),
        ),
    ),

    'RETURN_VALUE': Recipe(
        semantic_uop='_RETURN_VALUE',
        terminator=True,
        body=(
            AsObjectSteal(
                ref='retval',
                out='res',
            ),
        ),
    ),

}
