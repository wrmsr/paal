"""
What must hold of a graph between passes. A pass that breaks one of these is found here, by name, and not three layers
down as a wrong value (docs/51).
"""
import typing as ta

from ...opinfo.intrinsics import StoreLocal as IntrinsicStoreLocal
from .graphs import Block
from .graphs import Branch
from .graphs import ForIter
from .graphs import Graph
from .graphs import Leave
from .graphs import Raise
from .graphs import Return
from .graphs import Send
from .graphs import Yield
from .graphs import dominates
from .graphs import dominators
from .ops import MEMBER_FLOAT_KINDS
from .ops import MEMBER_INT_KINDS
from .ops import MEMBER_KINDS
from .ops import MEMBER_LOAD_LEAVES
from .ops import MEMBER_STORE_LEAVES
from .ops import AllocInstance
from .ops import ArrayBuf
from .ops import ArrayCacheLoad
from .ops import ArrayCacheSuspend
from .ops import ArrayDoubleItem
from .ops import ArrayIntItem
from .ops import ArrayUnlock
from .ops import BoolNot
from .ops import BoolOf
from .ops import BoxBool
from .ops import BoxFloat
from .ops import BoxInt
from .ops import BuildDict
from .ops import BuildEmptyDict
from .ops import BuildEmptySet
from .ops import BuildList
from .ops import BuildTuple
from .ops import BytesConcat
from .ops import Close
from .ops import Compare
from .ops import ConstInt
from .ops import DictGet
from .ops import DictItem
from .ops import DictPop
from .ops import Dup
from .ops import FloatBinary
from .ops import FloatCompare
from .ops import Generic
from .ops import GuardFunction
from .ops import GuardGlobal
from .ops import GuardIs
from .ops import GuardNoFrameObject
from .ops import GuardType
from .ops import GuardUnshadowed
from .ops import GuardVersionSet
from .ops import IntAbs
from .ops import IntBinary
from .ops import IntCompare
from .ops import IntToFloat
from .ops import IntToStr
from .ops import IsNone
from .ops import IsSame
from .ops import IsTrue
from .ops import LoadField
from .ops import LoadMember
from .ops import MakeContainer
from .ops import MaterializeLocal
from .ops import Op
from .ops import PolyEq
from .ops import Release
from .ops import SetAdd
from .ops import SetDiscard
from .ops import StoreArrayDouble
from .ops import StoreArrayInt
from .ops import StoreDictItem
from .ops import StoreLocal
from .ops import StoreMember
from .ops import StrConcat
from .ops import StructCheckOffset
from .ops import StructPack
from .ops import StructPackInto
from .ops import StructUnpackByteArray
from .ops import StructUnpackBytes
from .ops import SwapLocal
from .ops import TupleSplice
from .ops import UnboxFloat
from .ops import UnboxInt
from .ops import VirtualBoundMethod
from .ops import VirtualDict
from .ops import VirtualDictIter
from .ops import VirtualEmptyDict
from .ops import VirtualEnumIter
from .ops import VirtualList
from .ops import VirtualRangeIter
from .ops import VirtualRecord
from .ops import VirtualSeqIter
from .ops import VirtualSetIter
from .ops import VirtualTuple
from .ops import VirtualTupleIter
from .ops import WeakrefNew
from .reps import Rep
from .values import Phi
from .values import Value


##


class VerifyError(Exception):
    pass


# what an instruction's arguments must be, by position
_ARG_REPS: ta.Mapping[type, tuple[Rep, ...]] = {
    Dup: (Rep.REF,),
    Close: (Rep.REF,),
    StoreLocal: (Rep.REF,),
    SwapLocal: (Rep.REF,),
    GuardType: (Rep.REF,),
    GuardIs: (Rep.REF,),
    GuardUnshadowed: (Rep.REF,),
    GuardVersionSet: (Rep.REF,),
    LoadField: (Rep.REF,),
    UnboxInt: (Rep.REF,),
    UnboxFloat: (Rep.REF,),
    IntToFloat: (Rep.INT,),
    BoxInt: (Rep.INT,),
    BoxFloat: (Rep.FLOAT,),
    BoxBool: (Rep.BOOL,),
    IntBinary: (Rep.INT, Rep.INT),
    FloatBinary: (Rep.FLOAT, Rep.FLOAT),
    IntCompare: (Rep.INT, Rep.INT),
    FloatCompare: (Rep.FLOAT, Rep.FLOAT),
    IsTrue: (Rep.REF,),
    IsNone: (Rep.REF,),
    IsSame: (Rep.REF, Rep.REF),
    BoolNot: (Rep.BOOL,),
    BoolOf: (Rep.REF,),
}

# the instructions that can leave to the interpreter, and so say with what frame
_NUMBER_REPS = (
    Rep.INT,
    Rep.FLOAT,
)

_NEEDS_STATE = (
    AllocInstance,
    WeakrefNew,
    UnboxInt,
    UnboxFloat,
    Generic,
    GuardNoFrameObject,
    Release,
    GuardType,
    GuardUnshadowed,
    GuardVersionSet,
    LoadField,
    GuardFunction,
    BoolOf,
    GuardIs,
    GuardGlobal,
)


def verify(graph: Graph) -> None:
    order = graph.reachable()
    in_graph = set(order)
    idom = dominators(order)

    where: dict[Value, tuple[Block, int]] = {}
    for b in order:
        for phi in b.phis:
            if phi in where:
                raise VerifyError(f'{phi.name} defined twice')
            where[phi] = (b, -1)

        for i, op in enumerate(b.ops):
            if op in where:
                raise VerifyError(f'{op.name} defined twice')
            where[op] = (b, i)

    def defined_at(v: Value, block: Block, index: int, what: str) -> None:
        # `v` is defined on every path to position `index` of `block` (len(ops) and beyond: its end)
        if v not in where:
            raise VerifyError(f'{what} uses {v.name}, which no reachable block defines')
        if v.rep is None:
            raise VerifyError(f'{what} uses {v.name}, which defines nothing')
        vb, vi = where[v]
        if vb is block:
            if vi >= index:
                raise VerifyError(f'{what} uses {v.name} before its definition in {block.name}')

        elif not dominates(idom, vb, block):
            raise VerifyError(f'{what} in {block.name} uses {v.name} of {vb.name}, which does not dominate it')

    for b in order:
        if b.term is None:
            raise VerifyError(f'{b.name} has no terminator')

        for s in b.successors():
            if b not in s.preds:
                raise VerifyError(f'{b.name} -> {s.name}, which does not list it as a predecessor')

        for p in b.preds:
            if p in in_graph and b not in p.successors():
                raise VerifyError(f'{b.name} lists {p.name} as a predecessor; it is not one')

        if b.phis and any(len(p.successors()) != 1 for p in b.preds):
            raise VerifyError(f'{b.name} has phis and a predecessor with another way to go (an edge needs a block)')

        for phi in b.phis:
            if len(phi.incoming) != len(b.preds):
                raise VerifyError(f'{phi.name} has {len(phi.incoming)} values for {len(b.preds)} predecessors')

            for p, v in zip(b.preds, phi.incoming):
                if p not in in_graph:
                    continue
                defined_at(v, p, len(p.ops) + 1, f'{phi.name} (from {p.name})')
                if isinstance(v, (
                        VirtualTuple,
                        VirtualList,
                        VirtualDict,
                        VirtualEmptyDict,
                        VirtualBoundMethod,
                        VirtualRecord,
                        VirtualSeqIter,
                        VirtualTupleIter,
                        VirtualEnumIter,
                        VirtualDictIter,
                        VirtualSetIter,
                        VirtualRangeIter,
                )):
                    raise VerifyError(f'{phi.name} takes virtual value {v.name}')

                if v.rep is not phi.rep:
                    raise VerifyError(f'{phi.name} is {phi.rep} and takes {v.name}, a {v.rep}')

        for i, op in enumerate(b.ops):
            what = f'{op.name} ({op.mnemonic})'
            for v in op.operands():
                defined_at(v, b, i, what)

            for ai, a in enumerate(op.args):
                if isinstance(a, (
                        VirtualTuple,
                        VirtualList,
                        VirtualDict,
                        VirtualEmptyDict,
                        VirtualBoundMethod,
                        VirtualRecord,
                        VirtualSeqIter,
                        VirtualTupleIter,
                        VirtualEnumIter,
                        VirtualDictIter,
                        VirtualSetIter,
                        VirtualRangeIter,
                )):
                    if (
                        isinstance(a, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)) and
                        (
                            (isinstance(op, VirtualRecord) and ai >= 1) or
                            isinstance(op, (VirtualTuple, VirtualList)) or
                            (
                                isinstance(op, VirtualDict) and
                                (ai - (1 if op.nullable else 0)) >= 0 and
                                (ai - (1 if op.nullable else 0)) % 2 == 1
                            ) or
                            (isinstance(op, MaterializeLocal) and ai == 0)
                        )
                    ):
                        continue

                    raise VerifyError(f'{what} takes virtual value {a.name}')

            if (
                isinstance(op, (VirtualTuple, VirtualRecord, VirtualList, VirtualDict)) and
                any(a.rep is None for a in op.args)
            ):
                raise VerifyError(f'{what} takes a void argument')

            if isinstance(op, VirtualList) and op.nullable and (not op.args or op.args[0].rep is not Rep.BOOL):
                raise VerifyError(f'{what} nullable requires BOOL tag as arg 0')

            if isinstance(op, VirtualDict):
                off_d = 1 if op.nullable else 0
                if op.nullable and (not op.args or op.args[0].rep is not Rep.BOOL):
                    raise VerifyError(f'{what} nullable requires BOOL tag as arg 0')
                if (len(op.args) - off_d) % 2 != 0:
                    raise VerifyError(f'{what} requires even number of key/value arguments')
                if any(op.args[off_d + 2 * k].rep is not Rep.REF for k in range((len(op.args) - off_d) // 2)):
                    raise VerifyError(f'{what} keys must be REF')

            if isinstance(op, (BuildEmptyDict, BuildEmptySet)) and op.args:
                raise VerifyError(f'{what} takes no arguments')

            if isinstance(op, BuildDict) and (
                    not (2 <= len(op.args) <= 16) or
                    len(op.args) % 2 != 0 or
                    any(a.rep is not Rep.REF for a in op.args) or
                    len(op.owned) != len(op.args)
            ):
                raise VerifyError(f'{what} takes 1..8 REF (key, val) pairs matching owned flags')

            if isinstance(op, AllocInstance) and (
                    len(op.args) not in (0, 1) or (len(op.args) == 1 and op.args[0].rep is not Rep.REF)
            ):
                raise VerifyError(f'{what} takes 0 or 1 REF arguments')

            reps = _ARG_REPS.get(type(op), type(op).ARG_REPS)
            if reps is not None:
                if len(op.args) != len(reps):
                    raise VerifyError(f'{what} takes {len(reps)} arguments, has {len(op.args)}')

                for a, rep in zip(op.args, reps):
                    if a.rep is not rep:
                        raise VerifyError(f'{what} takes a {rep}, has {a.name}, a {a.rep}')

            if isinstance(op, MaterializeLocal) and (
                    len(op.args) not in (1, 2) or (
                        op.args[0].rep not in _NUMBER_REPS and
                        not isinstance(op.args[0], (VirtualRecord, VirtualTuple, VirtualList, VirtualDict))
                    ) or
                    (len(op.args) == 2 and op.args[1].rep is not Rep.BOOL)):
                raise VerifyError(
                    f'{what} takes a machine number or VirtualRecord/VirtualTuple/VirtualList/VirtualDict,'
                    ' and a flag at most',
                )

            if (isinstance(op, _NEEDS_STATE) or op.LEAVES) and op.state is None:
                raise VerifyError(f'{what} can leave and has no frame state')

            if (
                isinstance(op, IntBinary) and
                op.checked and
                op.op not in ('min', 'max', 'and', 'or', 'xor') and
                op.state is None
            ):
                raise VerifyError(f'{what} can leave and has no frame state')

            if isinstance(op, IntAbs) and op.checked and op.state is None:
                raise VerifyError(f'{what} can leave and has no frame state')

            if isinstance(op, VirtualSeqIter):
                want = (Rep.REF, Rep.INT, Rep.INT) if op.sliced else (Rep.REF,)
                if len(op.args) != len(want) or any(a.rep is not r for a, r in zip(op.args, want)):
                    raise VerifyError(f'{what} takes {want}, has {[a.rep for a in op.args]}')

            if isinstance(op, VirtualTupleIter) and (
                    not (1 <= len(op.args) <= 4) or any(a.rep is not Rep.REF for a in op.args)):
                raise VerifyError(f'{what} takes 1..4 REF arguments')

            if isinstance(op, IntToFloat) and op.exact and op.state is None:
                raise VerifyError(f'{what} is exact and has no frame state')

            if (
                isinstance(op, VirtualRangeIter) and
                op.state is None and
                not (isinstance(op.args[2], ConstInt) and op.args[2].value != 0)
            ):
                raise VerifyError(f'{what} has dynamic step and no frame state')

            if isinstance(op, DictPop):
                want_n = 3 if op.has_default else 2
                if len(op.args) != want_n or any(a.rep is not Rep.REF for a in op.args):
                    raise VerifyError(f'{what} takes {want_n} REF arguments')

            if isinstance(op, Release) and (not op.args or any(a.rep is not Rep.REF for a in op.args)):
                raise VerifyError(f'{what} takes references')

            if isinstance(op, Release) and op.observed:
                _check_exact(op.state, what)

            if isinstance(op, MakeContainer) and any(a.rep is not Rep.REF for a in op.args):
                raise VerifyError(f'{what} takes references')

            if isinstance(op, (BuildTuple, BuildList)) and (
                    any(a.rep is not Rep.REF for a in op.args) or len(op.owned) != len(op.args)):
                raise VerifyError(f'{what} takes references matching owned flags')

            if (
                isinstance(op, (StrConcat, BytesConcat)) and
                (len(op.args) < 2 or any(a.rep is not Rep.REF for a in op.args))
            ):
                raise VerifyError(f'{what} takes >= 2 REF arguments')

            if isinstance(op, TupleSplice):
                if not (1 <= len(op.kinds) <= 8):
                    raise VerifyError(f'{what} expects 1..8 parts, has {len(op.kinds)}')
                want_ts: list[Rep] = []
                for k in op.kinds:
                    if k in (-1, -2):
                        want_ts.append(Rep.REF)
                    elif 0 <= k <= 3:
                        want_ts.extend((Rep.REF, Rep.INT, Rep.INT))
                    else:
                        raise VerifyError(f'{what} invalid part kind {k}')
                if len(op.args) != len(want_ts) or any(a.rep is not r for a, r in zip(op.args, want_ts)):
                    raise VerifyError(f'{what} args mismatch kinds={op.kinds}: {[a.rep for a in op.args]}')

            if isinstance(op, IntToStr) and (len(op.args) != 1 or op.args[0].rep not in (Rep.INT, Rep.REF)):
                raise VerifyError(f'{what} takes 1 INT or REF argument')

            if (
                isinstance(op, (SetAdd, SetDiscard)) and
                (
                    len(op.args) != 2 or
                    op.args[0].rep is not Rep.REF or
                    op.args[1].rep not in (Rep.REF, Rep.INT)
                )
            ):
                raise VerifyError(f'{what} takes (REF, REF|INT), has {[a.rep for a in op.args]}')

            if (
                isinstance(op, DictItem) and
                (
                    len(op.args) != 2 or
                    op.args[0].rep is not Rep.REF or
                    op.args[1].rep not in (Rep.REF, Rep.INT)
                )
            ):
                raise VerifyError(f'{what} takes (REF, REF|INT), has {[a.rep for a in op.args]}')

            if (
                isinstance(op, (DictGet, StoreDictItem)) and
                (
                    len(op.args) != 3 or
                    op.args[0].rep is not Rep.REF or
                    op.args[1].rep not in (Rep.REF, Rep.INT) or
                    op.args[2].rep is not Rep.REF
                )
            ):
                raise VerifyError(f'{what} takes (REF, REF|INT, REF), has {[a.rep for a in op.args]}')

            if isinstance(op, LoadMember):
                if op.kind not in MEMBER_KINDS:
                    raise VerifyError(f'{what} has invalid member kind {op.kind!r}')
                want_rep = (
                    Rep.INT if op.kind in MEMBER_INT_KINDS
                    else Rep.FLOAT if op.kind in MEMBER_FLOAT_KINDS
                    else Rep.BOOL
                )
                if op.rep is not want_rep:
                    raise VerifyError(f'{what} ({op.kind}) has rep {op.rep}, expected {want_rep}')
                if op.kind in MEMBER_LOAD_LEAVES and op.state is None:
                    raise VerifyError(f'{what} ({op.kind}) can leave and has no frame state')

            if isinstance(op, StoreMember):
                if op.kind not in MEMBER_KINDS:
                    raise VerifyError(f'{what} has invalid member kind {op.kind!r}')
                want_vrep = (
                    Rep.INT if op.kind in MEMBER_INT_KINDS
                    else Rep.FLOAT if op.kind in MEMBER_FLOAT_KINDS
                    else Rep.BOOL
                )
                if len(op.args) != 2 or op.args[0].rep is not Rep.REF or op.args[1].rep is not want_vrep:
                    raise VerifyError(
                        f'{what} ({op.kind}) takes (REF, {want_vrep}), has {[a.rep for a in op.args]}',
                    )
                if op.rep is not None:
                    raise VerifyError(f'{what} defines a value ({op.rep})')
                if op.kind in MEMBER_STORE_LEAVES and op.checked and op.state is None:
                    raise VerifyError(f'{what} ({op.kind}) can leave and has no frame state')

            if isinstance(op, (StructPack, StructPackInto)):
                nfields = len(op.plan.fields)
                if op.plan.size <= 0 or nfields == 0:
                    raise VerifyError(f'{what} has invalid plan {op.plan!r}')
                if isinstance(op, StructPackInto):
                    if (
                        len(op.args) not in (2 + nfields, 4 + nfields) or
                        op.args[0].rep is not Rep.REF or
                        op.args[1].rep is not Rep.INT or
                        (
                            len(op.args) == 4 + nfields and
                            (op.args[-2].rep is not Rep.INT or op.args[-1].rep is not Rep.INT)
                        )
                    ):
                        raise VerifyError(
                            f'{what} takes (REF, INT, {nfields} fields[, INT, INT]), has {[a.rep for a in op.args]}',
                        )
                    if op.rep is not None:
                        raise VerifyError(f'{what} defines a value ({op.rep})')
                    fargs = op.args[2:2 + nfields]
                else:
                    if len(op.args) != nfields:
                        raise VerifyError(f'{what} takes {nfields} field args, has {len(op.args)}')
                    fargs = op.args
                for f, a in zip(op.plan.fields, fargs):
                    if f.kind in ('i64', 'u64'):
                        if a.rep not in (Rep.INT, Rep.REF):
                            raise VerifyError(f'{what} ({f.kind}) takes INT|REF, has {a.rep}')
                    elif f.kind in MEMBER_INT_KINDS:
                        if a.rep is not Rep.INT:
                            raise VerifyError(f'{what} ({f.kind}) takes INT, has {a.rep}')
                    elif f.kind in MEMBER_FLOAT_KINDS:
                        if a.rep is not Rep.FLOAT:
                            raise VerifyError(f'{what} ({f.kind}) takes FLOAT, has {a.rep}')
                    elif f.kind == 'bool':
                        if a.rep is not Rep.BOOL:
                            raise VerifyError(f'{what} (bool) takes BOOL, has {a.rep}')
                    else:
                        raise VerifyError(f'{what} has invalid field kind {f.kind!r}')

            if isinstance(op, StructCheckOffset) and op.size <= 0:
                raise VerifyError(f'{what} has invalid size {op.size}')

            if isinstance(op, (StructUnpackBytes, StructUnpackByteArray)):
                if op.kind not in MEMBER_KINDS:
                    raise VerifyError(f'{what} has invalid kind {op.kind!r}')
                want_srep = (
                    Rep.INT if op.kind in MEMBER_INT_KINDS
                    else Rep.FLOAT if op.kind in MEMBER_FLOAT_KINDS
                    else Rep.BOOL
                )
                if op.rep is not want_srep:
                    raise VerifyError(f'{what} ({op.kind}) has rep {op.rep}, expected {want_srep}')
                if isinstance(op, StructUnpackBytes) and op.kind in MEMBER_LOAD_LEAVES and op.state is None:
                    raise VerifyError(f'{what} ({op.kind}) can leave and has no frame state')
                if isinstance(op, StructUnpackByteArray):
                    if op.total_size <= 0:
                        raise VerifyError(f'{what} has invalid total_size {op.total_size}')
                    if (
                            len(op.args) not in (2, 4) or
                            op.args[0].rep is not Rep.REF or
                            op.args[1].rep is not Rep.INT or
                            (len(op.args) == 4 and (op.args[2].rep is not Rep.INT or op.args[3].rep is not Rep.INT))
                    ):
                        raise VerifyError(
                            f'{what} takes (REF, INT[, INT, INT]), has {[a.rep for a in op.args]}',
                        )

            if isinstance(op, ArrayBuf) and op.lock_slot < -1:
                raise VerifyError(f'{what} has invalid lock_slot {op.lock_slot}')

            if isinstance(op, ArrayUnlock):
                if op.slot < 0 or op.args or op.rep is not None:
                    raise VerifyError(f'{what} has invalid ArrayUnlock (slot={op.slot}, args={op.args}, rep={op.rep})')

            if isinstance(op, ArrayCacheLoad):
                if (
                        op.rep is not None or
                        len(op.owner_classes) != len(op.args) or
                        any(a.rep is not Rep.REF for a in op.args) or
                        not op.specs or
                        any(
                            s < 0 or a_idx < 0 or a_idx >= len(op.args) or
                            (off >= 0 and op.owner_classes[a_idx] is None)
                            for s, a_idx, off, _ in op.specs
                        )
                ):
                    raise VerifyError(f'{what} has invalid ArrayCacheLoad')

            if isinstance(op, ArrayCacheSuspend):
                if op.lo < 0 or op.count <= 0 or op.args or op.rep is not None:
                    raise VerifyError(f'{what} has invalid ArrayCacheSuspend (lo={op.lo}, count={op.count})')

            if isinstance(op, (ArrayDoubleItem, ArrayIntItem)):
                want_a = (Rep.REF, Rep.INT) if len(op.args) == 2 else (Rep.REF, Rep.INT, Rep.INT, Rep.INT)
                if len(op.args) not in (2, 4) or any(a.rep is not r for a, r in zip(op.args, want_a)):
                    raise VerifyError(f'{what} takes (REF, INT[, INT, INT]), has {[a.rep for a in op.args]}')
                if isinstance(op, ArrayIntItem) and len(op.args) == 4 and isinstance(op.args[2], ArrayBuf):
                    if op.args[2].fmt != op.fmt:
                        raise VerifyError(f'{what} fmt {op.fmt!r} != ArrayBuf fmt {op.args[2].fmt!r}')

            if isinstance(op, StoreArrayDouble):
                want_sd = (
                    (Rep.REF, Rep.INT, Rep.FLOAT) if len(op.args) == 3 else
                    (Rep.REF, Rep.INT, Rep.FLOAT, Rep.INT, Rep.INT)
                )
                if len(op.args) not in (3, 5) or any(a.rep is not r for a, r in zip(op.args, want_sd)):
                    raise VerifyError(f'{what} takes (REF, INT, FLOAT[, INT, INT]), has {[a.rep for a in op.args]}')

            if isinstance(op, StoreArrayInt):
                want_si = (
                    (Rep.REF, Rep.INT, Rep.INT) if len(op.args) == 3 else
                    (Rep.REF, Rep.INT, Rep.INT, Rep.INT, Rep.INT)
                )
                if len(op.args) not in (3, 5) or any(a.rep is not r for a, r in zip(op.args, want_si)):
                    raise VerifyError(f'{what} takes (REF, INT, INT[, INT, INT]), has {[a.rep for a in op.args]}')
                if len(op.args) == 5 and isinstance(op.args[3], ArrayBuf) and op.args[3].fmt != op.fmt:
                    raise VerifyError(f'{what} fmt {op.fmt!r} != ArrayBuf fmt {op.args[3].fmt!r}')

            if isinstance(op, PolyEq):
                want_n = 1 if op.mode in ('none', 'empty_list', 'empty_dict') else 2
                if len(op.args) != want_n or any(a.rep is not Rep.REF for a in op.args):
                    raise VerifyError(f'{what} takes {want_n} REF args, has {[a.rep for a in op.args]}')

            if isinstance(op, (Compare, MakeContainer)) and op.state is None:
                raise VerifyError(f'{what} has no frame state')

            if isinstance(op, Generic):
                pending_ok = op.instr.opinfo.name == 'JUMP_BACKWARD' or (
                    op.instr.opinfo.control == 'next' and
                    op.state is not None and
                    op.state.callee is None and
                    not any(isinstance(s, IntrinsicStoreLocal) for s in op.instr.opinfo.recipe)
                )
                _check_exact(op.state, what, pending=pending_ok)

        term = b.term
        end = len(b.ops) + 1
        for v in term.operands():
            defined_at(v, b, end, f'{b.name}\'s terminator')

        if isinstance(term, Branch) and term.cond.rep is not Rep.BOOL:
            raise VerifyError(f'{b.name} branches on {term.cond.name}, a {term.cond.rep}')

        if isinstance(term, Return) and term.value.rep is None:
            raise VerifyError(f'{b.name} returns nothing')

        if (
            isinstance(term, Return) and
            isinstance(term.value, (
                VirtualTuple,
                VirtualList,
                VirtualDict,
                VirtualEmptyDict,
                VirtualBoundMethod,
                VirtualRecord,
                VirtualSeqIter,
                VirtualTupleIter,
                VirtualEnumIter,
                VirtualDictIter,
                VirtualSetIter,
                VirtualRangeIter,
            ))
        ):
            raise VerifyError(f'{b.name} returns virtual value {term.value.name}')

        if isinstance(term, ForIter):
            if term.state.callee is None:
                _check_exact(term.state, f'{b.name}\'s FOR_ITER', pending=True)

            elif len(term.state.callee.stack) < 2 or term.state.callee.stack[-2].value.rep is not Rep.REF:
                raise VerifyError(f'{b.name}\'s in-body FOR_ITER has no REF iterator')

        if isinstance(term, (Yield, Send, Raise)):
            _check_exact(term.state, f'{b.name}\'s {term.instr.opinfo.name}')

        if isinstance(term, (ForIter, Leave)) and term.state is None:
            raise VerifyError(f'{b.name}\'s terminator has no frame state')


def _check_exact(state: ta.Any, what: str, *, pending: bool = False) -> None:
    # A frame an instruction runs on holds objects: nothing is boxed on the way there but on a path that leaves.
    # `pending`: the instruction writes pending locals back itself on the paths of it that run Python (a back-edge's
    # check, FOR_ITER); any other runs with none.
    if state is None:
        return

    for e in state.stack:
        if e.value.rep is not Rep.REF or e.local is not None:
            raise VerifyError(f'{what} runs on a frame holding {e.value.name}, a {e.value.rep}')

    if state.pending and not pending:
        raise VerifyError(f'{what} runs on a frame with pending locals')

    for _, v in state.pending:
        if (
            (
                v.rep is Rep.REF and
                not isinstance(v, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict))
            ) or
            v.rep is Rep.BOOL
        ):
            raise VerifyError(f'{what}: a pending local is {v.name}, a {v.rep}')


def is_op(v: Value) -> bool:
    return isinstance(v, Op)


def is_phi(v: Value) -> bool:
    return isinstance(v, Phi)
