"""Declarative bitflag traits and dense numeric identifiers for HIR `Op` subclasses."""
import enum
import itertools


##


class OpTraits(enum.IntFlag):
    NONE = 0

    # Side-effect and aliasing semantics
    NON_CLOBBERING = 1 << 0
    BOX_UNBOX_BARRIER = 1 << 1
    NON_ESCAPING_USE = 1 << 2
    CAN_LEAVE = 1 << 3
    INIT_PURE = 1 << 19
    HEAP_FREE = 1 << 26

    # Container mutation markers
    LIST_MUT = 1 << 4
    DICT_MUT = 1 << 5
    SET_MUT = 1 << 6
    ARRAY_MUT = 1 << 7

    # Value / purity properties
    NEVER_NONE = 1 << 8
    DEFINITELY_NON_NULL = 1 << 9
    DEAD_PURE = 1 << 10
    FRESH_OWNED = 1 << 11
    FRESH_UNIQUE_ALLOC = 1 << 12
    NON_NULL_DEF = 1 << 13
    PROVES_NON_NULL_ARG0 = 1 << 14

    # Ownership / borrowing properties
    BORROW_ONLY = 1 << 15
    BORROWING_ARGS = 1 << 16

    # Virtualization properties
    VIRTUAL = 1 << 17
    VIRTUAL_LOOP_ITER = 1 << 18
    VIRTUAL_VALUE = 1 << 20
    VIRTUAL_COMPOSITE = 1 << 21
    VIRTUAL_REF_ITER = 1 << 22

    # Structural / category properties
    ARRAY_ITEM = 1 << 23
    CALL = 1 << 24
    NEEDS_STATE = 1 << 25


_OP_ID_COUNTER = itertools.count(0)


def next_op_id() -> int:
    return next(_OP_ID_COUNTER)
