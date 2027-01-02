"""Compiled per-`Op` invariant verification rules for `verifying.verify`."""
import array
import typing as ta

from ...opinfo.intrinsics import StoreLocal as IntrinsicStoreLocal
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher
from .ops import MEMBER_FLOAT_KINDS
from .ops import MEMBER_INT_KINDS
from .ops import MEMBER_KINDS
from .ops import MEMBER_LOAD_LEAVES
from .ops import MEMBER_STORE_LEAVES
from .ops import UNBOXED_RET_MULTI
from .ops import AllocInstance
from .ops import ArrayBuf
from .ops import ArrayCacheLoad
from .ops import ArrayCacheSuspend
from .ops import ArrayDoubleItem
from .ops import ArrayIntItem
from .ops import ArrayUnlock
from .ops import BuildDict
from .ops import BuildEmptyDict
from .ops import BuildEmptySet
from .ops import BuildIntList
from .ops import BuildList
from .ops import BuildTuple
from .ops import ByteArrayItem
from .ops import BytesConcat
from .ops import BytesItem
from .ops import CallBound
from .ops import CallGetter
from .ops import CallKnown
from .ops import Compare
from .ops import Const
from .ops import ConstInt
from .ops import DictGet
from .ops import DictItem
from .ops import DictPop
from .ops import ExtractOut
from .ops import Generic
from .ops import IntAbs
from .ops import IntBinary
from .ops import IntListAppend
from .ops import IntListCheckLen
from .ops import IntListItem
from .ops import IntListLen
from .ops import IntListPop
from .ops import IntListReduce
from .ops import IntListStore
from .ops import IntToFloat
from .ops import IntToStr
from .ops import IntWideChain
from .ops import Item
from .ops import LoadMember
from .ops import MakeContainer
from .ops import MaterializeLocal
from .ops import ObjectLock
from .ops import Op
from .ops import PolyEq
from .ops import Release
from .ops import SetAdd
from .ops import SetDiscard
from .ops import StoreArrayDouble
from .ops import StoreArrayInt
from .ops import StoreByteArrayItem
from .ops import StoreDictItem
from .ops import StoreField
from .ops import StoreListInt
from .ops import StoreMember
from .ops import StrConcat
from .ops import StructCheckOffset
from .ops import StructPack
from .ops import StructPackInto
from .ops import StructUnpackByteArray
from .ops import StructUnpackBytes
from .ops import TupleFloatItem
from .ops import TupleIntItem
from .ops import TupleSplice
from .ops import VirtualDict
from .ops import VirtualFunc
from .ops import VirtualList
from .ops import VirtualRangeIter
from .ops import VirtualSeqIter
from .ops import VirtualTuple
from .ops import VirtualTupleIter
from .ops import VirtualZipIter
from .ops import ZipVal
from .ops import is_raw_int_list_val
from .ops import unpack_unboxed_sig_full
from .optraits import VIRTUAL_COMPOSITE_OPS
from .reps import Rep


##


class VerifyError(Exception):
    pass


_NUMBER_REPS = (
    Rep.INT,
    Rep.FLOAT,
)


def _what(op: Op) -> str:
    return f'{op.name} ({op.mnemonic})'


def _member_rep(kind: str) -> Rep:
    if kind in MEMBER_INT_KINDS:
        return Rep.INT
    if kind in MEMBER_FLOAT_KINDS:
        return Rep.FLOAT
    return Rep.BOOL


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
                (v.rep is Rep.REF and type(v) not in VIRTUAL_COMPOSITE_OPS and not is_raw_int_list_val(v)) or
                v.rep is Rep.BOOL
        ):
            raise VerifyError(f'{what}: a pending local is {v.name}, a {v.rep}')


##


_rb: RuleBuilder[None, None] = RuleBuilder(
    name='verify_ops',
    pass_ctx=False,
    infallible=True,
)


@_rb.on()
def _v_virtual_list(op: VirtualList) -> None:
    if op.nullable and (not op.args or op.args[0].rep is not Rep.BOOL):
        raise VerifyError(f'{_what(op)} nullable requires BOOL tag as arg 0')


@_rb.on()
def _v_virtual_dict(op: VirtualDict) -> None:
    off_d = 1 if op.nullable else 0
    if op.nullable and (not op.args or op.args[0].rep is not Rep.BOOL):
        raise VerifyError(f'{_what(op)} nullable requires BOOL tag as arg 0')
    if (len(op.args) - off_d) % 2 != 0:
        raise VerifyError(f'{_what(op)} requires even number of key/value arguments')
    if any(op.args[off_d + 2 * k].rep is not Rep.REF for k in range((len(op.args) - off_d) // 2)):
        raise VerifyError(f'{_what(op)} keys must be REF')


@_rb.on()
def _v_build_empty(op: BuildEmptyDict | BuildEmptySet) -> None:
    if op.args:
        raise VerifyError(f'{_what(op)} takes no arguments')


@_rb.on()
def _v_build_dict(op: BuildDict) -> None:
    if (
            not (2 <= len(op.args) <= 16) or
            len(op.args) % 2 != 0 or
            any(a.rep is not Rep.REF for a in op.args) or
            len(op.owned) != len(op.args)
    ):
        raise VerifyError(f'{_what(op)} takes 1..8 REF (key, val) pairs matching owned flags')


@_rb.on()
def _v_alloc_instance(op: AllocInstance) -> None:
    if op.args:
        raise VerifyError(f'{_what(op)} takes no arguments')


@_rb.on()
def _v_materialize_local(op: MaterializeLocal) -> None:
    if (
            len(op.args) not in (1, 2) or
            (
                op.args[0].rep not in _NUMBER_REPS and
                type(op.args[0]) not in VIRTUAL_COMPOSITE_OPS and
                not is_raw_int_list_val(op.args[0])
            ) or
            (len(op.args) == 2 and op.args[1].rep is not Rep.BOOL)
    ):
        raise VerifyError(
            f'{_what(op)} takes a machine number, VirtualRecord/VirtualTuple/VirtualList/VirtualDict,'
            ' or BuildIntList, and a flag at most',
        )


@_rb.on()
def _v_build_int_list(op: BuildIntList) -> None:
    if op.slot < 0 or (op.alt_slot >= 0 and op.alt_slot == op.slot):
        raise VerifyError(f'{_what(op)} has invalid slot={op.slot} alt_slot={op.alt_slot}')
    start = 0
    if op.alt_slot >= 0:
        if not op.args or op.args[0].rep is not Rep.REF:
            raise VerifyError(f'{_what(op)} with alt_slot requires REF prev_hdr as arg 0')
        start = 1
    elem_rep = Rep.FLOAT if op.is_float else Rep.INT
    if op.repeat:
        if op.state is None:
            raise VerifyError(f'{_what(op)} repeat requires frame state')
        if len(op.args) - start != 2:
            raise VerifyError(f'{_what(op)} repeat requires (fill, count) args')
        if op.args[start].rep is not elem_rep:
            raise VerifyError(f'{_what(op)} repeat fill arg must be {elem_rep}, got {op.args[start].rep}')
        if op.args[start + 1].rep is not Rep.INT:
            raise VerifyError(f'{_what(op)} repeat count arg must be INT, got {op.args[start + 1].rep}')
        return
    if len(op.args) - start > 64:
        raise VerifyError(f'{_what(op)} has > 64 initial elements')
    for ai, a in enumerate(op.args[start:], start):
        if a.rep is not elem_rep:
            raise VerifyError(f'{_what(op)} init arg {ai} must be {elem_rep}, got {a.rep}')


@_rb.on()
def _v_int_list_item_or_store(op: IntListItem | IntListStore) -> None:
    if op.checked and op.state is None:
        raise VerifyError(f'{_what(op)} is checked and has no frame state')
    if not isinstance(op.args[0], BuildIntList):
        raise VerifyError(f'{_what(op)} arg 0 must be BuildIntList, got {op.args[0].name}')
    if op.args[0].is_float != op.is_float:
        raise VerifyError(f'{_what(op)} is_float mismatch with {op.args[0].name}')
    elem_rep = Rep.FLOAT if op.is_float else Rep.INT
    if isinstance(op, IntListItem):
        if op.rep is not elem_rep:
            raise VerifyError(f'{_what(op)} rep must be {elem_rep}, got {op.rep}')
    elif len(op.args) != 3 or op.args[1].rep is not Rep.INT or op.args[2].rep is not elem_rep:
        raise VerifyError(f'{_what(op)} requires (REF, INT, {elem_rep}) args')


@_rb.on()
def _v_int_list_append_or_len(op: IntListAppend | IntListLen) -> None:
    if not isinstance(op.args[0], BuildIntList):
        raise VerifyError(f'{_what(op)} arg 0 must be BuildIntList, got {op.args[0].name}')
    if isinstance(op, IntListAppend):
        if op.args[0].is_float != op.is_float:
            raise VerifyError(f'{_what(op)} is_float mismatch with {op.args[0].name}')
        elem_rep = Rep.FLOAT if op.is_float else Rep.INT
        if len(op.args) != 2 or op.args[1].rep is not elem_rep:
            raise VerifyError(f'{_what(op)} requires (REF, {elem_rep}) args')


@_rb.on()
def _v_int_list_pop_or_reduce(op: IntListPop | IntListReduce) -> None:
    if not isinstance(op.args[0], BuildIntList):
        raise VerifyError(f'{_what(op)} arg 0 must be BuildIntList, got {op.args[0].name}')
    if op.args[0].is_float != op.is_float:
        raise VerifyError(f'{_what(op)} is_float mismatch with {op.args[0].name}')
    elem_rep = Rep.FLOAT if op.is_float else Rep.INT
    if op.rep is not elem_rep:
        raise VerifyError(f'{_what(op)} rep must be {elem_rep}, got {op.rep}')
    if isinstance(op, IntListReduce):
        if op.kind not in ('sum', 'min', 'max'):
            raise VerifyError(f'{_what(op)} has invalid kind {op.kind!r}')
        if op.kind == 'sum' and op.is_float:
            raise VerifyError(f'{_what(op)} float sum is disallowed (Neumaier summation required)')


@_rb.on()
def _v_int_list_check_len(op: IntListCheckLen) -> None:
    if not isinstance(op.args[0], BuildIntList):
        raise VerifyError(f'{_what(op)} arg 0 must be BuildIntList, got {op.args[0].name}')
    if op.size < 0:
        raise VerifyError(f'{_what(op)} has negative size {op.size}')


@_rb.on()
def _v_int_binary(op: IntBinary) -> None:
    if op.wrapping and (op.checked or op.state is not None or op.u32_wrap):
        raise VerifyError(f'{_what(op)} is wrapping and must be unchecked with no frame state')
    if op.u32_wrap:
        if op.checked or op.state is not None:
            raise VerifyError(f'{_what(op)} u32_wrap must be unchecked with no frame state')
        if op.op not in ('add', 'sub', 'mul', 'lshift', 'and', 'or', 'xor'):
            raise VerifyError(f'{_what(op)} u32_wrap unsupported op {op.op!r}')
        if op.op == 'lshift' and not (isinstance(op.args[1], ConstInt) and 0 <= op.args[1].value < 32):
            raise VerifyError(f'{_what(op)} u32_wrap lshift requires const shift 0..31')
    if op.checked and op.op not in ('min', 'max', 'and', 'or', 'xor') and op.state is None:
        raise VerifyError(f'{_what(op)} can leave and has no frame state')


@_rb.on()
def _v_int_wide_chain(op: IntWideChain) -> None:
    if op.mode not in ('wrap_u64', 'wide_i128', 'exact_i64'):
        raise VerifyError(f'{_what(op)} has invalid mode {op.mode!r}')
    if not op.steps or not op.args:
        raise VerifyError(f'{_what(op)} requires non-empty steps and args')
    if any(a.rep is not Rep.INT for a in op.args):
        raise VerifyError(f'{_what(op)} requires Rep.INT args')
    for s_name, idx, _rev, cval in op.steps:
        if op.mode == 'exact_i64' and s_name not in ('lshift', 'rshift', 'and', 'or', 'xor', 'add', 'sub', 'mul'):
            raise VerifyError(f'{_what(op)} exact_i64 step {s_name!r} is unsupported')
        if idx >= 0:
            if idx >= len(op.args):
                raise VerifyError(f'{_what(op)} step arg_index {idx} out of bounds')
        elif cval is None or not (-(1 << 63) <= cval < (1 << 63)):
            raise VerifyError(f'{_what(op)} step const_i64 {cval!r} out of i64 range')
    if op.can_leave and op.state is None:
        raise VerifyError(f'{_what(op)} can leave and has no frame state')


@_rb.on()
def _v_int_abs(op: IntAbs) -> None:
    if op.checked and op.state is None:
        raise VerifyError(f'{_what(op)} can leave and has no frame state')


@_rb.on()
def _v_virtual_seq_iter(op: VirtualSeqIter) -> None:
    want = (Rep.REF, Rep.INT, Rep.INT) if op.sliced else (Rep.REF,)
    if len(op.args) != len(want) or any(a.rep is not r for a, r in zip(op.args, want)):
        raise VerifyError(f'{_what(op)} takes {want}, has {[a.rep for a in op.args]}')


@_rb.on()
def _v_virtual_func(op: VirtualFunc) -> None:
    if not op.args or any(a.rep is not Rep.REF for a in op.args):
        raise VerifyError(f'{_what(op)} takes >= 1 REF arguments')


@_rb.on()
def _v_virtual_tuple_iter(op: VirtualTupleIter) -> None:
    if not (1 <= len(op.args) <= 4) or any(a.rep is not Rep.REF for a in op.args):
        raise VerifyError(f'{_what(op)} takes 1..4 REF arguments')


_ZIP_VALID_KINDS: tuple[type | None, ...] = (None, list, tuple, bytes, str, range, array.array)


@_rb.on()
def _v_virtual_zip_iter(op: VirtualZipIter) -> None:
    if not (2 <= len(op.args) <= 4) or any(a.rep is not Rep.REF for a in op.args):
        raise VerifyError(f'{_what(op)} takes 2..4 REF arguments')
    if len(op.kinds) != len(op.args) or any(k not in _ZIP_VALID_KINDS for k in op.kinds):
        raise VerifyError(f'{_what(op)} has invalid kinds {op.kinds!r}')
    for j, a in enumerate(op.args):
        if isinstance(a, VirtualTuple):
            if op.kinds[j] is not tuple or not (1 <= len(a.args) <= 8):
                raise VerifyError(f'{_what(op)} has invalid VirtualTuple arg {j}')
    if op.unboxed_reps and (
            len(op.unboxed_reps) != len(op.args) or
            any(r not in (None, Rep.INT, Rep.FLOAT) for r in op.unboxed_reps)
    ):
        raise VerifyError(f'{_what(op)} has invalid unboxed_reps {op.unboxed_reps!r}')


@_rb.on()
def _v_zip_val(op: ZipVal) -> None:
    if not (0 <= op.index <= 3) or op.rep not in (Rep.REF, Rep.INT, Rep.FLOAT):
        raise VerifyError(f'{_what(op)} has invalid index={op.index} rep={op.rep}')


@_rb.on()
def _v_int_to_float(op: IntToFloat) -> None:
    if op.exact and op.state is None:
        raise VerifyError(f'{_what(op)} is exact and has no frame state')


@_rb.on()
def _v_virtual_range_iter(op: VirtualRangeIter) -> None:
    if op.state is None and not (isinstance(op.args[2], ConstInt) and op.args[2].value != 0):
        raise VerifyError(f'{_what(op)} has dynamic step and no frame state')


@_rb.on()
def _v_dict_pop(op: DictPop) -> None:
    want_n = 3 if op.has_default else 2
    if len(op.args) != want_n or any(a.rep is not Rep.REF for a in op.args):
        raise VerifyError(f'{_what(op)} takes {want_n} REF arguments')


@_rb.on()
def _v_release(op: Release) -> None:
    if not op.args or any(a.rep is not Rep.REF for a in op.args):
        raise VerifyError(f'{_what(op)} takes references')
    if op.observed:
        _check_exact(op.state, _what(op))


@_rb.on()
def _v_make_container(op: MakeContainer) -> None:
    if any(a.rep is not Rep.REF for a in op.args):
        raise VerifyError(f'{_what(op)} takes references')
    if op.state is None:
        raise VerifyError(f'{_what(op)} has no frame state')


@_rb.on()
def _v_build_seq(op: BuildTuple | BuildList) -> None:
    if any(a.rep is not Rep.REF for a in op.args) or len(op.owned) != len(op.args):
        raise VerifyError(f'{_what(op)} takes references matching owned flags')


@_rb.on()
def _v_concat(op: StrConcat | BytesConcat) -> None:
    if len(op.args) < 2 or any(a.rep is not Rep.REF for a in op.args):
        raise VerifyError(f'{_what(op)} takes >= 2 REF arguments')


@_rb.on()
def _v_tuple_splice(op: TupleSplice) -> None:
    if not (1 <= len(op.kinds) <= 8):
        raise VerifyError(f'{_what(op)} expects 1..8 parts, has {len(op.kinds)}')
    want_ts: list[Rep] = []
    for k in op.kinds:
        if k in (-1, -2):
            want_ts.append(Rep.REF)
        elif 0 <= k <= 3:
            want_ts.extend((Rep.REF, Rep.INT, Rep.INT))
        else:
            raise VerifyError(f'{_what(op)} invalid part kind {k}')
    if len(op.args) != len(want_ts) or any(a.rep is not r for a, r in zip(op.args, want_ts)):
        raise VerifyError(f'{_what(op)} args mismatch kinds={op.kinds}: {[a.rep for a in op.args]}')


@_rb.on()
def _v_int_to_str(op: IntToStr) -> None:
    if len(op.args) != 1 or op.args[0].rep not in (Rep.INT, Rep.REF):
        raise VerifyError(f'{_what(op)} takes 1 INT or REF argument')


@_rb.on()
def _v_ref_key_2(op: SetAdd | SetDiscard | DictItem) -> None:
    if len(op.args) != 2 or op.args[0].rep is not Rep.REF or op.args[1].rep not in (Rep.REF, Rep.INT):
        raise VerifyError(f'{_what(op)} takes (REF, REF|INT), has {[a.rep for a in op.args]}')


@_rb.on()
def _v_ref_key_3(op: DictGet | StoreDictItem) -> None:
    if (
            len(op.args) != 3 or
            op.args[0].rep is not Rep.REF or
            op.args[1].rep not in (Rep.REF, Rep.INT) or
            op.args[2].rep is not Rep.REF
    ):
        raise VerifyError(f'{_what(op)} takes (REF, REF|INT, REF), has {[a.rep for a in op.args]}')


@_rb.on()
def _v_load_member(op: LoadMember) -> None:
    if op.kind not in MEMBER_KINDS:
        raise VerifyError(f'{_what(op)} has invalid member kind {op.kind!r}')
    want_rep = _member_rep(op.kind)
    if op.rep is not want_rep:
        raise VerifyError(f'{_what(op)} ({op.kind}) has rep {op.rep}, expected {want_rep}')
    if op.kind in MEMBER_LOAD_LEAVES and op.state is None:
        raise VerifyError(f'{_what(op)} ({op.kind}) can leave and has no frame state')


@_rb.on()
def _v_store_member(op: StoreMember) -> None:
    if op.kind not in MEMBER_KINDS:
        raise VerifyError(f'{_what(op)} has invalid member kind {op.kind!r}')
    want_vrep = _member_rep(op.kind)
    if len(op.args) != 2 or op.args[0].rep is not Rep.REF or op.args[1].rep is not want_vrep:
        raise VerifyError(f'{_what(op)} ({op.kind}) takes (REF, {want_vrep}), has {[a.rep for a in op.args]}')
    if op.rep is not None:
        raise VerifyError(f'{_what(op)} defines a value ({op.rep})')
    if op.kind in MEMBER_STORE_LEAVES and op.checked and op.state is None:
        raise VerifyError(f'{_what(op)} ({op.kind}) can leave and has no frame state')


@_rb.on()
def _v_struct_pack(op: StructPack | StructPackInto) -> None:
    nfields = len(op.plan.fields)
    if op.plan.size <= 0 or nfields == 0:
        raise VerifyError(f'{_what(op)} has invalid plan {op.plan!r}')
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
                f'{_what(op)} takes (REF, INT, {nfields} fields[, INT, INT]), has {[a.rep for a in op.args]}',
            )
        if op.rep is not None:
            raise VerifyError(f'{_what(op)} defines a value ({op.rep})')
        fargs = op.args[2:2 + nfields]
    else:
        if len(op.args) != nfields:
            raise VerifyError(f'{_what(op)} takes {nfields} field args, has {len(op.args)}')
        fargs = op.args

    for f, a in zip(op.plan.fields, fargs):
        if f.kind in ('i64', 'u64'):
            if a.rep not in (Rep.INT, Rep.REF):
                raise VerifyError(f'{_what(op)} ({f.kind}) takes INT|REF, has {a.rep}')
        elif f.kind in MEMBER_INT_KINDS:
            if a.rep is not Rep.INT:
                raise VerifyError(f'{_what(op)} ({f.kind}) takes INT, has {a.rep}')
        elif f.kind in MEMBER_FLOAT_KINDS:
            if a.rep is not Rep.FLOAT:
                raise VerifyError(f'{_what(op)} ({f.kind}) takes FLOAT, has {a.rep}')
        elif f.kind == 'bool':
            if a.rep is not Rep.BOOL:
                raise VerifyError(f'{_what(op)} (bool) takes BOOL, has {a.rep}')
        else:
            raise VerifyError(f'{_what(op)} has invalid field kind {f.kind!r}')


@_rb.on()
def _v_struct_check_offset(op: StructCheckOffset) -> None:
    if op.size <= 0:
        raise VerifyError(f'{_what(op)} has invalid size {op.size}')


@_rb.on()
def _v_struct_unpack(op: StructUnpackBytes | StructUnpackByteArray) -> None:
    if op.kind not in MEMBER_KINDS:
        raise VerifyError(f'{_what(op)} has invalid kind {op.kind!r}')
    want_srep = _member_rep(op.kind)
    if op.rep is not want_srep:
        raise VerifyError(f'{_what(op)} ({op.kind}) has rep {op.rep}, expected {want_srep}')
    if isinstance(op, StructUnpackBytes) and op.kind in MEMBER_LOAD_LEAVES and op.state is None:
        raise VerifyError(f'{_what(op)} ({op.kind}) can leave and has no frame state')
    if isinstance(op, StructUnpackByteArray):
        if op.total_size <= 0:
            raise VerifyError(f'{_what(op)} has invalid total_size {op.total_size}')
        if (
                len(op.args) not in (2, 4) or
                op.args[0].rep is not Rep.REF or
                op.args[1].rep is not Rep.INT or
                (len(op.args) == 4 and (op.args[2].rep is not Rep.INT or op.args[3].rep is not Rep.INT))
        ):
            raise VerifyError(f'{_what(op)} takes (REF, INT[, INT, INT]), has {[a.rep for a in op.args]}')


@_rb.on()
def _v_array_buf(op: ArrayBuf) -> None:
    if op.lock_slot < -1:
        raise VerifyError(f'{_what(op)} has invalid lock_slot {op.lock_slot}')


@_rb.on()
def _v_object_lock(op: ObjectLock) -> None:
    if op.slot < 0 or op.rep is not None or op.state is None:
        raise VerifyError(f'{_what(op)} has invalid ObjectLock (slot={op.slot}, rep={op.rep}, state={op.state})')


@_rb.on()
def _v_store_field(op: StoreField) -> None:
    if op.locked and op.trylock_only:
        raise VerifyError(f'{_what(op)} cannot set both locked and trylock_only')
    if (op.locked or op.trylock_only) and (not op.keeps or op.fresh):
        raise VerifyError(
            f'{_what(op)} requires keeps=True and fresh=False for locked/trylock_only '
            f'(keeps={op.keeps}, fresh={op.fresh})',
        )


@_rb.on()
def _v_array_unlock(op: ArrayUnlock) -> None:
    if op.slot < 0 or op.args or op.rep is not None:
        raise VerifyError(f'{_what(op)} has invalid ArrayUnlock (slot={op.slot}, args={op.args}, rep={op.rep})')


@_rb.on()
def _v_array_cache_load(op: ArrayCacheLoad) -> None:
    if (
            op.rep is not None or
            len(op.owner_classes) != len(op.args) or
            any(a.rep is not Rep.REF for a in op.args) or
            not op.specs or
            any(
                s < 0 or a_idx < 0 or a_idx >= len(op.args) or (off >= 0 and op.owner_classes[a_idx] is None)
                for s, a_idx, off, _ in op.specs
            )
    ):
        raise VerifyError(f'{_what(op)} has invalid ArrayCacheLoad')


@_rb.on()
def _v_array_cache_suspend(op: ArrayCacheSuspend) -> None:
    if op.lo < 0 or op.count <= 0 or op.args or op.rep is not None:
        raise VerifyError(f'{_what(op)} has invalid ArrayCacheSuspend (lo={op.lo}, count={op.count})')


@_rb.on()
def _v_tuple_int_item(op: TupleIntItem | TupleFloatItem) -> None:
    if not (isinstance(op.args[0], Const) and type(op.args[0].obj) is tuple and op.args[0].obj):
        raise VerifyError(f'{_what(op)} arg 0 must be a non-empty Const tuple')
    if op.checked and op.state is None:
        raise VerifyError(f'checked {_what(op)} has no frame state')


@_rb.on()
def _v_bytes_item(op: BytesItem) -> None:
    if op.checked and op.state is None:
        raise VerifyError(f'checked {_what(op)} has no frame state')
    if not op.checked and op.landing is not None:
        raise VerifyError(f'unchecked {_what(op)} cannot carry landing')


@_rb.on()
def _v_bytearray_item(op: ByteArrayItem) -> None:
    want = (Rep.REF, Rep.INT) if len(op.args) == 2 else (Rep.REF, Rep.INT, Rep.INT, Rep.INT)
    if len(op.args) not in (2, 4) or any(a.rep is not r for a, r in zip(op.args, want)):
        raise VerifyError(f'{_what(op)} takes (REF, INT[, INT, INT]), has {[a.rep for a in op.args]}')
    if len(op.args) == 4 and (
            op.landing is not None or
            not isinstance(op.args[2], ArrayBuf) or
            op.args[2].typecode != 'ba'
    ):
        raise VerifyError(f'{_what(op)} has invalid hoisted bytearray args')


@_rb.on()
def _v_store_bytearray_item(op: StoreByteArrayItem) -> None:
    want = (Rep.REF, Rep.INT, Rep.INT) if len(op.args) == 3 else (Rep.REF, Rep.INT, Rep.INT, Rep.INT, Rep.INT)
    if len(op.args) not in (3, 5) or any(a.rep is not r for a, r in zip(op.args, want)):
        raise VerifyError(f'{_what(op)} takes (REF, INT, INT[, INT, INT]), has {[a.rep for a in op.args]}')
    if len(op.args) == 5 and (not isinstance(op.args[3], ArrayBuf) or op.args[3].typecode != 'ba'):
        raise VerifyError(f'{_what(op)} has invalid hoisted bytearray args')


@_rb.on()
def _v_item(op: Item) -> None:
    if len(op.args) == 2:
        if op.args[0].rep is not Rep.REF or op.args[1].rep is not Rep.INT:
            raise VerifyError(f'{_what(op)} takes (REF, INT), has {[a.rep for a in op.args]}')
        return
    if (
            op.kind is not list or
            len(op.args) != 4 or
            op.args[0].rep is not Rep.REF or
            op.args[1].rep is not Rep.INT or
            op.args[2].rep is not Rep.INT or
            op.args[3].rep is not Rep.INT or
            not isinstance(op.args[2], ArrayBuf) or
            op.args[2].typecode != 'list'
    ):
        raise VerifyError(f'{_what(op)} has invalid hoisted list args {[a.rep for a in op.args]}')


@_rb.on()
def _v_store_list_int(op: StoreListInt) -> None:
    if len(op.args) == 3:
        if op.args[0].rep is not Rep.REF or op.args[1].rep is not Rep.INT or op.args[2].rep is not Rep.REF:
            raise VerifyError(f'{_what(op)} takes (REF, INT, REF), has {[a.rep for a in op.args]}')
        return
    if (
            len(op.args) != 5 or
            op.args[0].rep is not Rep.REF or
            op.args[1].rep is not Rep.INT or
            op.args[2].rep is not Rep.REF or
            op.args[3].rep is not Rep.INT or
            op.args[4].rep is not Rep.INT or
            not isinstance(op.args[3], ArrayBuf) or
            op.args[3].typecode != 'list'
    ):
        raise VerifyError(f'{_what(op)} has invalid hoisted list args {[a.rep for a in op.args]}')


@_rb.on()
def _v_array_item(op: ArrayDoubleItem | ArrayIntItem) -> None:
    want_a = (Rep.REF, Rep.INT) if len(op.args) == 2 else (Rep.REF, Rep.INT, Rep.INT, Rep.INT)
    if len(op.args) not in (2, 4) or any(a.rep is not r for a, r in zip(op.args, want_a)):
        raise VerifyError(f'{_what(op)} takes (REF, INT[, INT, INT]), has {[a.rep for a in op.args]}')
    if (
            isinstance(op, ArrayIntItem) and
            len(op.args) == 4 and
            isinstance(op.args[2], ArrayBuf) and
            op.args[2].fmt != op.fmt
    ):
        raise VerifyError(f'{_what(op)} fmt {op.fmt!r} != ArrayBuf fmt {op.args[2].fmt!r}')
    if (
            isinstance(op, ArrayDoubleItem) and
            len(op.args) == 4 and
            isinstance(op.args[2], ArrayBuf) and
            op.args[2].typecode != op.fmt
    ):
        raise VerifyError(f'{_what(op)} fmt {op.fmt!r} != ArrayBuf typecode {op.args[2].typecode!r}')


@_rb.on()
def _v_store_array_double(op: StoreArrayDouble) -> None:
    want_sd = (
        (Rep.REF, Rep.INT, Rep.FLOAT) if len(op.args) == 3 else
        (Rep.REF, Rep.INT, Rep.FLOAT, Rep.INT, Rep.INT)
    )
    if len(op.args) not in (3, 5) or any(a.rep is not r for a, r in zip(op.args, want_sd)):
        raise VerifyError(f'{_what(op)} takes (REF, INT, FLOAT[, INT, INT]), has {[a.rep for a in op.args]}')
    if len(op.args) == 5 and isinstance(op.args[3], ArrayBuf) and op.args[3].typecode != op.fmt:
        raise VerifyError(f'{_what(op)} fmt {op.fmt!r} != ArrayBuf typecode {op.args[3].typecode!r}')


@_rb.on()
def _v_store_array_int(op: StoreArrayInt) -> None:
    want_si = (
        (Rep.REF, Rep.INT, Rep.INT) if len(op.args) == 3 else
        (Rep.REF, Rep.INT, Rep.INT, Rep.INT, Rep.INT)
    )
    if len(op.args) not in (3, 5) or any(a.rep is not r for a, r in zip(op.args, want_si)):
        raise VerifyError(f'{_what(op)} takes (REF, INT, INT[, INT, INT]), has {[a.rep for a in op.args]}')
    if len(op.args) == 5 and isinstance(op.args[3], ArrayBuf) and op.args[3].fmt != op.fmt:
        raise VerifyError(f'{_what(op)} fmt {op.fmt!r} != ArrayBuf fmt {op.args[3].fmt!r}')


@_rb.on()
def _v_poly_eq(op: PolyEq) -> None:
    want_n = 1 if op.mode in ('none', 'empty_list', 'empty_dict') else 2
    if len(op.args) != want_n or any(a.rep is not Rep.REF for a in op.args):
        raise VerifyError(f'{_what(op)} takes {want_n} REF args, has {[a.rep for a in op.args]}')


@_rb.on()
def _v_extract_out(op: ExtractOut) -> None:
    if len(op.args) != 1 or not isinstance(op.args[0], (CallKnown, CallBound)):
        raise VerifyError(f'{_what(op)} must take 1 CallKnown/CallBound argument')
    sig = op.args[0].unboxed_sig
    if not sig:
        raise VerifyError(f'{_what(op)} source {op.args[0].name} has no committed unboxed_sig')
    info = unpack_unboxed_sig_full(sig)
    if info.ret_kind != UNBOXED_RET_MULTI or not (0 <= op.index < info.n_out):
        raise VerifyError(f'{_what(op)} index {op.index} invalid for sig={sig:#x}')
    want_rep = info.out_reps[op.index]
    if op.rep is not want_rep:
        raise VerifyError(f'{_what(op)} has rep {op.rep}, expected {want_rep}')


@_rb.on()
def _v_call_getter(op: CallGetter) -> None:
    if not (1 <= len(op.args) <= 3) or any(a.rep is not Rep.REF for a in op.args):
        raise VerifyError(f'{_what(op)} takes 1..3 REF arguments')
    if op.state is None:
        raise VerifyError(f'{_what(op)} has no frame state')
    if bool(op.getattr_addr) != op.getattr_hook:
        raise VerifyError(
            f'{_what(op)} getattr_addr={op.getattr_addr:#x} disagrees with getattr_hook={op.getattr_hook}',
        )


@_rb.on()
def _v_compare(op: Compare) -> None:
    if op.state is None:
        raise VerifyError(f'{_what(op)} has no frame state')


@_rb.on()
def _v_generic(op: Generic) -> None:
    pending_ok = op.instr.opinfo.name == 'JUMP_BACKWARD' or (
        op.instr.opinfo.control == 'next' and
        op.state is not None and
        op.state.callee is None and
        not any(isinstance(s, IntrinsicStoreLocal) for s in op.instr.opinfo.recipe)
    )
    _check_exact(op.state, _what(op), pending=pending_ok)


_DEFAULT_VERIFY_OP_RULES: RuleSet[None, None] = _rb.build()


def default_verify_op_rules() -> RuleSet[None, None]:
    return _DEFAULT_VERIFY_OP_RULES


default_verify_op_matcher = define_matcher(default_verify_op_rules, module=__name__)
