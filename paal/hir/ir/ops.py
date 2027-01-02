"""
The instructions of the graph. Each is a `Value` - what it computes - or defines nothing (a store, a close).

Two kinds sit side by side. *Typed* instructions work on values where they are - a guard, an unboxing, a machine add -
and never run Python: one that cannot go on leaves through its `state` (the interpreter takes the frame over, at an
instruction it then runs itself). A *generic* instruction is a bytecode instruction as the interpreter runs it: the
frame is brought up to its `state` first, the instruction runs on the frame, and what it leaves there is picked up
with `LoadStack`.
"""
import types
import typing as ta

from ...bytecode.decoding import DecodedInstr
from ...sites.caches import RecordCtor
from ...utils import dataclasses as dc
from .reps import Rep
from .states import FrameState
from .structs import StructPlan
from .traits import OpTraits
from .traits import next_op_id
from .values import Phi
from .values import Value


##


# Typed unboxed frameless calling convention signature packing (`fast_unboxed_target`).
# 64-bit signature layout (bit 63 is always 0 so sig > 0 in signed & unsigned 64-bit; 0 = none):
#   bits  0.. 6 : arg_int_mask   (bit i = 1 iff param i is passed as raw s59 int64_t instead of PyObject*)
#   bits  8.. 9 : ret_kind       (0=OBJ, 1=INT, 2=FLOAT via out_buf, 3=MULTI via out_buf)
#   bits 10..13 : nparams        (exact co_argcount + co_kwonlyargcount, 0..7)
#   bits 14..20 : arg_float_mask (bit i = 1 iff param i is passed as raw IEEE-754 double; disjoint from arg_int_mask)
#   bits 21..22 : multi_kind     (0=TUPLE, 1=RECORD when ret_kind == UNBOXED_RET_MULTI)
#   bits 23..25 : n_out          (1..4 output slots when ret_kind == UNBOXED_RET_MULTI, else 0)
#   bits 26..33 : out_reps       (4 x 2-bit slot rep codes: 0=REF, 1=INT, 2=FLOAT, 3=BOOL)
#   bits 34..62 : shape_hash     (non-zero 29-bit record shape fingerprint for MULTI_RECORD, else 0)
UNBOXED_RET_OBJ: int = 0
UNBOXED_RET_INT: int = 1
UNBOXED_RET_FLOAT: int = 2
UNBOXED_RET_MULTI: int = 3

UNBOXED_MULTI_TUPLE: int = 0
UNBOXED_MULTI_RECORD: int = 1

UNBOXED_SLOT_REF: int = 0
UNBOXED_SLOT_INT: int = 1
UNBOXED_SLOT_FLOAT: int = 2
UNBOXED_SLOT_BOOL: int = 3

UNBOXED_MAX_OUT: int = 4

_SLOT_CODE_TO_REP: tuple[Rep, ...] = (Rep.REF, Rep.INT, Rep.FLOAT, Rep.BOOL)
_REP_TO_SLOT_CODE: ta.Mapping[Rep, int] = frozendict({
    Rep.REF: UNBOXED_SLOT_REF,
    Rep.INT: UNBOXED_SLOT_INT,
    Rep.FLOAT: UNBOXED_SLOT_FLOAT,
    Rep.BOOL: UNBOXED_SLOT_BOOL,
})

_S59_MIN: int = -(1 << 59)
_S59_MAX: int = (1 << 59) - 1


def is_s59_int(obj: object) -> bool:
    return type(obj) is int and _S59_MIN <= obj <= _S59_MAX


class UnboxedSigInfo(ta.NamedTuple):
    arg_int_mask: int
    arg_float_mask: int
    ret_kind: int
    nparams: int
    multi_kind: int
    n_out: int
    out_rep_codes: tuple[int, ...]
    shape_hash: int

    @property
    def out_reps(self) -> tuple[Rep, ...]:
        return tuple(_SLOT_CODE_TO_REP[c] for c in self.out_rep_codes)


class UnboxedRetShape(ta.NamedTuple):
    """
    Process-local shape descriptor for `UNBOXED_RET_MULTI` callees (`clone_clean`-safe NamedTuple).
    For `kind == 'record'`, `stores_rw` owns a copy of the `RecordCtor` store table so callers pinning the shape
    stay 100% immune to callee recompilation or GC.
    """

    kind: str  # 'tuple' | 'record'
    out_rep_codes: tuple[int, ...]
    shape_hash: int = 0
    cls: type | None = None
    ctor: RecordCtor | None = None
    init_ver: int = 0
    stores_rw: ta.Any = None

    @property
    def out_reps(self) -> tuple[Rep, ...]:
        return tuple(_SLOT_CODE_TO_REP[c] for c in self.out_rep_codes)


def unboxed_shape_hash(
        cls_id: int,
        version: int,
        field_map: tuple[tuple[int, int], ...],
        init_code_id: int,
        init_ver: int,
        cell_addr: int,
) -> int:
    """Compute a non-zero 29-bit FNV-1a fingerprint for a `UNBOXED_MULTI_RECORD` shape."""

    h = 2166136261
    for x in (cls_id, version, init_code_id, init_ver, cell_addr, len(field_map)):
        v = x & 0xFFFF_FFFF_FFFF_FFFF
        h = ((h ^ (v & 0xFFFF_FFFF)) * 16777619) & 0xFFFF_FFFF
        h = ((h ^ (v >> 32)) * 16777619) & 0xFFFF_FFFF
    for off, idx in field_map:
        h = ((h ^ (off & 0xFFFF_FFFF)) * 16777619) & 0xFFFF_FFFF
        h = ((h ^ (idx & 0xFFFF_FFFF)) * 16777619) & 0xFFFF_FFFF
    out = (h ^ (h >> 29)) & 0x1FFF_FFFF
    return out if out != 0 else 1


def pack_unboxed_sig(
        arg_int_mask: int,
        ret_kind: int,
        nparams: int,
        *,
        arg_float_mask: int = 0,
        multi_kind: int = 0,
        out_reps: ta.Sequence[Rep | int] = (),
        shape_hash: int = 0,
) -> int:
    if arg_int_mask == 0 and arg_float_mask == 0 and ret_kind == UNBOXED_RET_OBJ:
        return 0
    sig = (
        (arg_int_mask & 0x7F) |
        ((ret_kind & 0x3) << 8) |
        ((nparams & 0xF) << 10) |
        ((arg_float_mask & 0x7F) << 14)
    )
    if ret_kind == UNBOXED_RET_MULTI:
        n_out = len(out_reps)
        rep_bits = 0
        for k, r in enumerate(out_reps):
            code = _REP_TO_SLOT_CODE[r] if isinstance(r, Rep) else int(r)
            rep_bits |= (code & 0x3) << (2 * k)
        sig |= (
            ((multi_kind & 0x3) << 21) |
            ((n_out & 0x7) << 23) |
            ((rep_bits & 0xFF) << 26) |
            ((shape_hash & 0x1FFF_FFFF) << 34)
        )
    return sig


def unpack_unboxed_sig(sig: int) -> tuple[int, int, int]:
    return sig & 0x7F, (sig >> 8) & 0x3, (sig >> 10) & 0xF


def unpack_unboxed_sig_full(sig: int) -> UnboxedSigInfo:
    arg_int_mask = sig & 0x7F
    ret_kind = (sig >> 8) & 0x3
    nparams = (sig >> 10) & 0xF
    arg_float_mask = (sig >> 14) & 0x7F
    if ret_kind == UNBOXED_RET_MULTI:
        multi_kind = (sig >> 21) & 0x3
        n_out = (sig >> 23) & 0x7
        rep_bits = (sig >> 26) & 0xFF
        out_rep_codes = tuple((rep_bits >> (2 * k)) & 0x3 for k in range(n_out))
        shape_hash = (sig >> 34) & 0x1FFF_FFFF
    else:
        multi_kind = 0
        n_out = 0
        out_rep_codes = ()
        shape_hash = 0
    return UnboxedSigInfo(
        arg_int_mask=arg_int_mask,
        arg_float_mask=arg_float_mask,
        ret_kind=ret_kind,
        nparams=nparams,
        multi_kind=multi_kind,
        n_out=n_out,
        out_rep_codes=out_rep_codes,
        shape_hash=shape_hash,
    )


# How the printer names an object of the program's that the graph refers to. A graph is printed at every compile, on
# a compile thread: nothing here may run the program's code - no `repr` (a `__repr__`), no `getattr` (a
# `__getattr__`, a property), no `isinstance` (a `__class__` property). An object's exact type is asked with
# `type()`; a class's name is read through `type`'s own getter, past whatever its metaclass would answer.
_CLASS_NAME = type.__dict__['__name__']
_CLASS_QUALNAME = type.__dict__['__qualname__']

_PLAIN_REPR = (
    int,
    float,
    bool,
    str,
    bytes,
    complex,
    type(None),
)


def class_name(cls: type) -> str:
    """`cls.__name__`, whatever `cls`'s metaclass would say."""

    return ta.cast(str, _CLASS_NAME.__get__(cls))


def describe(obj: object) -> str:
    tp = type(obj)
    if type(tp) is type and tp in _PLAIN_REPR:
        return repr(obj)[:40]
    if tp is types.FunctionType:
        return f'<function {ta.cast(types.FunctionType, obj).__qualname__}>'
    if tp is types.BuiltinFunctionType:
        return f'<built-in function {ta.cast(types.BuiltinFunctionType, obj).__name__}>'
    if tp is types.CodeType:
        return f'<code {ta.cast(types.CodeType, obj).co_qualname}>'
    if issubclass(tp, type):
        return f"<class '{_CLASS_QUALNAME.__get__(obj)}'>"
    return f'<{class_name(tp)} at {id(obj):#x}>'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Op(Value):
    args: list[Value] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    state: FrameState | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    # What an instruction says of itself, for the verifier and the lowering (the older instructions are listed in
    # tables there): the representation each argument must have, and whether it can leave to the interpreter -
    # in which case it has a `state` to leave through.
    ARG_REPS: ta.ClassVar[tuple[Rep, ...] | None] = None
    LEAVES: ta.ClassVar[bool] = False
    # ... and whether its lowering has ways that meet again with a value each (the lowering keeps one word for it)
    MEETS: ta.ClassVar[bool] = False
    MEETS_W: ta.ClassVar[bool] = False
    # ... and how many words of the function's own it works in (the lowering keeps the most any instruction asks)
    SCRATCH: ta.ClassVar[int] = 0
    # Dense class identifier assigned on subclass creation, and declarative trait flags.
    OP_ID: ta.ClassVar[int] = -1
    TRAITS: ta.ClassVar[OpTraits] = OpTraits.NONE

    def __init_subclass__(cls, **kwargs: ta.Any) -> None:
        super().__init_subclass__(**kwargs)

        if 'OP_ID' not in cls.__dict__:
            cls.OP_ID = next_op_id()

    def operands(self) -> ta.Sequence[Value]:
        if self.state is None:
            return self.args
        return [*self.args, *self.state.values()]

    def replace_operands(self, repl: ta.Mapping[Value, Value]) -> None:
        self.args = [repl.get(v, v) for v in self.args]
        if self.state is not None:
            self.state = self.state.replaced(repl)

    @property
    def mnemonic(self) -> str:
        return type(self).__name__

    def attrs(self) -> str:
        return ''


# the frame


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class LoadLocal(Op):
    """A local's stack reference as its frame slot has it. The slot goes on owning what it refers to."""

    index: int
    rep: Rep | None = Rep.REF

    def attrs(self) -> str:
        return str(self.index)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StoreLocal(Op):
    """
    args[0], an owned stack reference, becomes the local's value, and the value it had is released: one whose
    release runs nothing (nothing was bound, or a number, a str).
    """

    index: int

    def attrs(self) -> str:
        return str(self.index)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class SwapLocal(Op):
    """
    args[0], an owned stack reference, becomes the local's value; the result is the reference the local held (or
    nothing), now the taker's to give up - with a `Release`, once the instruction's stores are all made.
    """

    index: int
    rep: Rep | None = Rep.REF

    def attrs(self) -> str:
        return str(self.index)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Release(Op):
    """
    Give up the reference args[0] holds (or nothing), whatever it is to. Where that runs nothing - the object lives
    on, or is one of those nothing is counted for - it is a few instructions and the code goes on as it was. Where
    it may deallocate the object, and so run Python (a finalizer, a weakref's callback), that happens on a path of
    its own, with the frame put in order as `state` first - the interpreter's frame after the instruction `at`, the
    rest of args (references the same instruction has still to give up) apart. The code then goes on as it was
    unless the Python that ran took a frame object: then the rest of args are given up too and the interpreter goes
    on from `state`.
    """

    at: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    # In a compile that takes the frame to be looked at whenever Python runs (the lifter's `observed`): the frame is
    # put in order as `state` first whatever the reference is to, the reference given up, and the code goes on -
    # reading the frame again, which is the lifter's to arrange.
    observed: bool = False
    # Proven backed by a live container/source at release time: cold path uses `paal_close_sr_check_nofin` and hands
    # over to the interpreter if a non-scalar actually deallocates, guaranteeing zero Python ran along the hot path
    # (`is_non_clobbering(op)` is True).
    quiet: bool = False
    # Whether the cold destructor path must check `frame->frame_obj != NULL` and deopt. False for releases in
    # non-looping exception-handler-only blocks (where `PyTraceBack_Here` already materialized `frame_obj` and
    # cached locals have been forgotten via `forget_locals`).
    check_frame: bool = True

    def attrs(self) -> str:
        return (
            f'@{self.at.offset}' +
            (' observed' if self.observed else '') +
            (' quiet' if self.quiet else '') +
            (' no-frame-check' if not self.check_frame else '')
        )


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class MaterializeLocal(Op):
    """
    A pending local gets its object, and the result is a borrow of it. The object is the one the local's slot shows
    where that is an int (a float) of exactly this value - the one the number was read out of, or the one made for it
    last time - and otherwise a new one, stored to the slot. So a local whose value has not changed is one object
    however often it is asked for, as it is in the interpreter.

    With a second argument, a flag: nothing is done where it is clear - the number is then not the local's value
    (see FrameState.live), the slot is as it should be, and the result is whatever the slot holds, nothing included.
    """

    index: int
    rep: Rep | None = Rep.REF

    def attrs(self) -> str:
        return str(self.index)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class LoadStack(Op):
    """The stack reference a generic instruction left in the frame's operand stack at `depth`, now this code's own."""

    depth: int
    non_null: bool = False
    rep: Rep | None = Rep.REF

    def attrs(self) -> str:
        return str(self.depth)


# constants


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Const(Op):
    """An object the code object keeps alive (a constant of its, or an immortal), as a borrowed stack reference."""

    obj: ta.Any = dc.field() | dc.field_options(repr_fn='short')
    rep: Rep | None = Rep.REF

    def attrs(self) -> str:
        return describe(self.obj)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ConstInt(Op):
    value: int
    rep: Rep | None = Rep.INT

    def attrs(self) -> str:
        return str(self.value)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ConstBool(Op):
    value: bool
    rep: Rep | None = Rep.BOOL

    def attrs(self) -> str:
        return str(self.value)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ConstFloat(Op):
    """A double, read out of the float object `obj` (which the code object keeps alive)."""

    obj: float
    rep: Rep | None = Rep.FLOAT

    def attrs(self) -> str:
        return repr(self.obj)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Null(Op):
    rep: Rep | None = Rep.REF


# references


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Dup(Op):
    """A reference of its own to what args[0] refers to."""

    rep: Rep | None = Rep.REF


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Close(Op):
    """Give up the reference args[0] holds: one to an object whose deallocation runs no Python (a number, a str)."""


# objects


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardType(Op):
    """
    args[0] is an instance of exactly `cls`, and `cls` is as it was planned with: its version tag is `version`. Else
    leave through `state`.
    """

    cls: type
    version: int

    def attrs(self) -> str:
        return f'{class_name(self.cls)}@{self.version}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardVersionSet(Op):
    """
    O(1) base-class subtype guard for polymorphic/megamorphic attribute/dict access: verifies `ob_type->tp_version_tag`
    is non-zero and present in an open-addressed `uint32_t` table backed by `SiteWords` (single-probe
    `table[ver & mask]` fast path with cold linear-probe collision fallback), proving `args[0]` belongs to a verified
    subclass of `base` sharing the exact `(kind, offset, member_kind, method_func)` for `attr`. Else leave through
    `state`.
    """

    base: type
    attr: str
    kind: str  # 'member' | 'slot' | 'store_member' | 'store_slot' | 'method' | 'dict_contains' | 'dict_getitem'
    offset: int = 0
    member_kind: str = ''
    method_func: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')
    versions: tuple[int, ...] = ()
    mask: int = 0
    extra_checks: tuple[tuple[str, str, int, str], ...] = ()

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return f'{class_name(self.base)}.{self.attr} {self.kind} n={len(self.versions)}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IsTypeVersion(Op):
    """
    Whether args[0] is an instance of exactly `cls` at `version`, as a flag (non-leaving): for polymorphic dispatch
    where a mismatch branches to another planned type instead of leaving to the interpreter.
    """

    cls: type
    version: int
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF,)

    def attrs(self) -> str:
        return f'{class_name(self.cls)}@{self.version}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardUnshadowed(Op):
    """
    args[0], an instance of `cls` (guarded), has no attribute of its own of the name a method plan is for: its values
    are inline still, and the class's shared keys are at `keys_version` - taken with the name absent from them.
    """

    cls: type
    keys_version: int
    valid_offset: int
    attr: str = ''
    managed_dict: bool = False

    def attrs(self) -> str:
        return (
            f'{class_name(self.cls)} keys@{self.keys_version}' +
            (f' .{self.attr}' if self.managed_dict and self.attr else '')
        )


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Landing:
    """
    Where a read that finds its attribute absent goes on, instead of raising AttributeError: the read stands under
    `except AttributeError:` with a body that cannot see the exception (paal.sites.handlers), so the raise, the
    traceback and the match are skipped and the code goes on past the match - the frame's stack unwound to the
    handler's level, then what the handler would have had there: the exception being handled before (as it is),
    and None where the new one would be. No exception is ever made.
    """

    # the block (ir.graphs.Block) gone on with: one entered from the frame, a successor of Dispatch
    entry: ta.Any = dc.field() | dc.field_options(repr_fn='short')
    level: int  # the handler's stack depth
    # the read's own bytecode offset, where the handler wants it below the exception
    lasti: int | None = dc.field() | dc.field_options(repr_fn='or_none')
    # True when `entry` is a dedicated `except StopIteration as e:` value-extracting landing expecting `e.value`
    # directly at `slot + 1` (skipping `StopIteration` allocation, `POP_EXCEPT`, and `DELETE_FAST e`).
    exc_value: bool = False
    exc_needs_int: bool = False


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class LoadField(Op):
    """
    A new reference to the value at `offset` in args[0], an instance of a guarded type: an instance value (its
    values inline still - `valid_offset`) or a __slots__ member (`valid_offset` 0). Leaves through `state` where
    there is none, or another thread replaced it meanwhile.
    """

    offset: int
    valid_offset: int
    attr: str = ''
    managed_dict: bool = False
    # The class has a plain value of the name too, which an instance that never set its own reads (a dataclass
    # field's default): where the slot is empty the result is `default` (kept alive by the graph), not a leave.
    has_default: bool = False
    default: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')
    # ... or the read's absence is expected, and goes on in this code (see Landing) instead of leaving
    landing: Landing | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    # Non-data descriptor on the class (e.g. `@cached_property`, `@dispatch.method(instance_cache=True)`):
    # on an empty inline slot, run `PyObject_GetAttr` on a cold side path instead of deopting/storming.
    cold_attr: str = ''
    cold_instr: DecodedInstr | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    cold_method_form: bool = False
    cold_next_offset: int = -1
    # Class-default read with managed-dict fallback (`offset == 0`): when inline values are valid and shared keys
    # still match `keys_version`, returns `default`; when materialized (`valid == 0`), probes `__dict__` with `default`.
    keys_version: int = 0
    cls: type | None = None
    rep: Rep | None = Rep.REF

    def attrs(self) -> str:
        return (
            (f'keys@{self.keys_version} .{self.attr}' if self.keys_version else f'+{self.offset}') +
            (' managed' if self.managed_dict else '') +
            (f' or {describe(self.default)}' if self.has_default else '') +
            (f' or getattr .{self.cold_attr}' if self.cold_attr else '') +
            (f' or land in {self.landing.entry.name}' if self.landing is not None else '')
        )


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ObjectGetAttr(Op):
    """
    `object.__getattribute__(args[0], args[1])` (including `super().__getattribute__(name)` when resolved to
    `object.__getattribute__`): lock-free per-site `(tp_version_tag, immortal_name)` 8-way cache for generic
    instance/slot/class/dict lookups, with a cold `PyObject_GenericGetAttr` fallback that stays in native code
    unless Python ran and exposed `frame_obj`, tripped `eval_breaker`, or invalidated deps.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    window_size: int
    next_offset: int
    observed: bool = False
    rep: Rep | None = Rep.REF

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True
    MEETS = True

    def attrs(self) -> str:
        return f'@{self.instr.offset} w={self.window_size}' + (' observed' if self.observed else '')


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GetAttrDefault(Op):
    """
    3-arg `builtins.getattr(args[0], attr, args[1])` with compile-time constant string `attr`: lock-free per-site
    8-way `tp_version_tag` cache covering both present attributes (`ATTR_INLINE`/`ATTR_SLOT`/`ATTR_CLASS`/`ATTR_DICT`)
    and proven-absent attributes (`ATTR_ABSENT` on strict `PyObject_GenericGetAttr` types), with a cold
    `PyObject_GetOptionalAttr` fallback that stays in native code unless Python ran and exposed `frame_obj`,
    tripped `eval_breaker`, or invalidated deps.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    attr: str
    window_size: int
    next_offset: int
    observed: bool = False
    rep: Rep | None = Rep.REF

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True
    MEETS = True

    def attrs(self) -> str:
        return f'{self.attr!r} @{self.instr.offset} w={self.window_size}' + (' observed' if self.observed else '')


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class LoadTupleItem(Op):
    """
    A new reference to item `index` of args[0], an instance of a guarded tuple subclass (a NamedTuple's field, read
    by name). Leaves through `state` where the tuple is shorter than that: one made so answers with IndexError.
    """

    index: int
    borrowed: bool = False
    rep: Rep | None = Rep.REF

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return f'[{self.index}] borrowed' if self.borrowed else f'[{self.index}]'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardClassVersion(Op):
    """
    args[0] - a class, itself - is as it was planned with: its own version tag is `version`, which anything that
    changes what the class or its bases have of any name clears. Else leave through `state`.
    """

    version: int

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return f'@{self.version}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StoreField(Op):
    """
    Store args[1] as the value at `offset` in args[0], an instance of the type that is at `version`: an instance
    value (`slot` false) or a __slots__ member. The owner takes a reference of its own; the operands' are whoever
    holds them to give up. The object is locked, its type and its values checked under the lock; anything not as
    planned leaves through `state` with nothing stored. What was there before is given up inside the store - which
    may run a finalizer: the instruction runs with the frame in order, as one that can run Python.

    `keeps`: in the body of a call spliced in, where nothing may run - what was there is not given up but is the
    instruction's value, a reference of the code's own (or nothing: the null reference), for the body to give up
    when it is done; the frame is not touched.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    version: int
    offset: int
    attr: str = ''
    cls: type | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    slot: bool = False
    keeps: bool = False
    fresh: bool = False
    owned: bool = False
    locked: bool = False
    trylock_only: bool = False
    consumed: int = 2

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True
    SCRATCH = 1  # (the word what was there comes back in)

    def attrs(self) -> str:
        out = f'+{self.offset} @{self.version}'
        if self.fresh:
            out += ' fresh'
        if self.locked:
            out += ' locked'
        elif self.trylock_only:
            out += ' trylock'
        return out


MEMBER_INT_KINDS: frozenset[str] = frozenset({
    'i8', 'u8', 'i16', 'u16', 'i32', 'u32', 'i64', 'u64',
})
MEMBER_FLOAT_KINDS: frozenset[str] = frozenset({'f32', 'f64'})
MEMBER_KINDS: frozenset[str] = MEMBER_INT_KINDS | MEMBER_FLOAT_KINDS | frozenset({'bool'})
MEMBER_BYTE_SIZES: ta.Mapping[str, int] = frozendict({
    'i8': 1, 'u8': 1, 'bool': 1,
    'i16': 2, 'u16': 2,
    'i32': 4, 'u32': 4, 'f32': 4,
    'i64': 8, 'u64': 8, 'f64': 8,
})
MEMBER_LOAD_LEAVES: frozenset[str] = frozenset({'i64', 'u64'})
MEMBER_STORE_LEAVES: frozenset[str] = frozenset({'i8', 'u8', 'i16', 'u16', 'i32', 'u32', 'u64'})


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class LoadMember(Op):
    """
    Raw scalar read of a primitive C `PyMemberDef` field at `offset` in args[0], an instance of a guarded type.
    Produces an unboxed `Rep.INT`, `Rep.FLOAT`, or `Rep.BOOL` with zero refcounting, zero null check, and zero
    locking. Only `'i64'` and `'u64'` can leave through `state` (when the value lies outside HIR's compact int range).
    """

    offset: int
    kind: str
    attr: str = ''
    cls: type | None = None
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF,)

    def attrs(self) -> str:
        return f'+{self.offset} {self.kind}' + (f' .{self.attr}' if self.attr else '')


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StoreMember(Op):
    """
    Raw scalar write of unboxed `args[1]` (`Rep.INT`, `Rep.FLOAT`, or `Rep.BOOL`) into a writable primitive C
    `PyMemberDef` field at `offset` in args[0], an instance of a guarded type. Zero refcounting, zero finalizers,
    and zero locking. Range-checked kinds (`MEMBER_STORE_LEAVES`) leave through `state` when out of C range so the
    interpreter executes `PyMember_SetOne` verbatim.
    """

    offset: int
    kind: str
    attr: str = ''
    checked: bool = True
    cls: type | None = None
    via_object_setattr: bool = False
    rep: Rep | None = None

    def attrs(self) -> str:
        return f'+{self.offset} {self.kind}' + (f' .{self.attr}' if self.attr else '')


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class LoadGetSet(Op):
    """Pure, infallible C getset_descriptor read (`getter(args[0], closure)`) behind a type guard."""

    attr: str
    getter_addr: int
    closure_addr: int
    rep: Rep | None = Rep.REF

    ARG_REPS = (Rep.REF,)

    def attrs(self) -> str:
        return f'.{self.attr}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class DeleteField(Op):
    """
    Delete the instance value at `offset` of args[0], an instance of a guarded type whose values are inline still
    (`valid_offset`; else leave through `state`). The value is given up by the interpreter's own delete, called with
    the frame in order - a finalizer may run. Where there is none: `landing`, if the delete stands under a handler
    that an absent attribute's raise is elided into (see Landing); else the delete raises, as it does.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    attr: str
    offset: int
    valid_offset: int
    landing: Landing | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    consumed: int = 1
    via_object_delattr: bool = False

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return f'.{self.attr} +{self.offset}' + (
            f' or land in {self.landing.entry.name}' if self.landing is not None else '')


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardIs(Op):
    """args[0] is the very object `obj` (kept alive by the graph). Else leave through `state`."""

    obj: ta.Any = dc.field() | dc.field_options(repr_fn='short')

    def attrs(self) -> str:
        return describe(self.obj)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardNoDict(Op):
    """
    args[0], of a type whose instances are given a dict on first use, has none yet: the word at `offset` in it is
    nothing. Else leave through `state`. (No dict, no attribute of its own to hide one of the type's.)
    """

    offset: int = 0

    ARG_REPS = (Rep.REF,)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardFieldIs(Op):
    """
    Raw borrowed field pointer comparison: verifies `args[0]`'s inline values are valid (if `valid_offset`), loads
    the word at `+offset`, and leaves through `state` unless it equals `id(obj)`. Zero refcount traffic (`obj` is
    pinned by the graph and the loaded word is compared without dereferencing).
    """

    offset: int
    valid_offset: int
    obj: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return f'+{self.offset} is {describe(self.obj)}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardCFunction(Op):
    """
    `args[0]` is a `builtin_function_or_method` (`PyCFunctionObject`) bound to the same C `PyMethodDef` and `__self__`
    as `func` (e.g. a local `from_bytes = int.from_bytes`); else leave through `state`. Immutable once created.
    """

    func: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return describe(self.func)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardCell(Op):
    """
    The cell `cell` holds the very object `obj` (both kept alive by the graph); else leave through `state`. A free
    variable of a closure whose body is spliced in, where what it holds is a definition - a function, a class, a
    module: read as the constant it has been (docs/87), as a global that is one is. Nothing is counted: the cell's
    word is compared, not followed.
    """

    cell: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')
    obj: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')

    LEAVES = True

    def attrs(self) -> str:
        return f'holds {describe(self.obj)}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardGlobal(Op):
    """
    The name `global_name`, looked up in `globals` and then `builtins`, is still the very object `obj` it was when
    this was compiled. Asked of a cell's watched word, which the runtime's dict watcher empties before the name's
    value changes (docs/55). Else leave through `state`, with the word refilled on the way, for next time. In a
    body spliced in - which has no frame for LOAD_GLOBAL to run on - the dicts are the callee's and the interpreter
    makes the call; in the function's own code (`own`) they are the ones its entry checked the frame runs with.
    """

    global_name: str
    obj: ta.Any = dc.field() | dc.field_options(repr_fn='short')
    globals: dict = dc.field() | dc.field_options(repr_fn='short')
    builtins: dict = dc.field() | dc.field_options(repr_fn='short')
    # the dicts are the compiled function's own, not a spliced callee's: right only in code whose entry checks that
    # the frame runs with them (a spliced callee's are its function's, which a guard on the function vouches for)
    own: bool = False

    def attrs(self) -> str:
        return f'{self.global_name} is {describe(self.obj)}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ReadGlobal(Op):
    """
    A new reference to what the name `global_name` is now - in `globals`, else in `builtins` - read from a cell's
    watched word, as GuardGlobal asks one: the word is the value while the runtime's dict watcher has not emptied
    it. For a global that is whatever the program last made it - a counter, a registry, a setting - where a guard
    on one object would keep failing. An empty word leaves through `state`, refilled on the way. `own`: as
    GuardGlobal's.
    """

    global_name: str
    globals: dict = dc.field() | dc.field_options(repr_fn='short')
    builtins: dict = dc.field() | dc.field_options(repr_fn='short')
    own: bool = True
    rep: Rep | None = Rep.REF

    LEAVES = True

    def attrs(self) -> str:
        return self.global_name


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardFunction(Op):
    """
    `func` is as it was when its body was spliced in.

    With the eval-frame hook that is one question: its version is `version` still - which assigning its code, its
    defaults or its vectorcall clears. In a session with no hook (`own`) the version is no use: this runtime gives
    every compiled function a vectorcall of its own there, which clears it - before docs/81 every splice was lost
    the moment its callee was compiled. So there the function is asked what the version stood for: it runs `code`,
    its defaults are `defaults`, and its vectorcall is the one every function is made with or the one this runtime
    gives. Either way a vectorcall of someone else's leaves: the call is the interpreter's.
    """

    func: ta.Any = dc.field() | dc.field_options(repr_fn='short')
    version: int
    code: ta.Any = dc.field() | dc.field_options(repr_fn='short')
    defaults: tuple | None = dc.field() | dc.field_options(repr_fn='short')
    kwdefaults: dict | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    own: bool = False

    def attrs(self) -> str:
        return f'{self.func.__qualname__}@{self.version}' + (' own' if self.own else '')


# numbers


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class UnboxInt(Op):
    """args[0]'s value, when it is exactly an int in the compact range; else leave through `state`."""

    maybe_null: bool = False  # the operand may be an empty slot's nothing: that leaves too
    rep: Rep | None = Rep.INT


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class UnboxFloat(Op):
    """args[0]'s value, when it is exactly a float; else leave through `state`."""

    maybe_null: bool = False  # the operand may be an empty slot's nothing: that leaves too
    rep: Rep | None = Rep.FLOAT


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class UnboxNumber(Op):
    """args[0]'s value as a double when it is an exact float or compact int; else leave through `state`."""

    rep: Rep | None = Rep.FLOAT

    ARG_REPS = (Rep.REF,)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntToFloat(Op):
    """Convert a machine s59 int to f64; when `exact=True`, leave through `state` if `|x| > 2**53`."""

    exact: bool = False
    rep: Rep | None = Rep.FLOAT

    def attrs(self) -> str:
        return 'exact' if self.exact else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class FloatToInt(Op):
    """Truncate finite double with `|x| < 2**59` toward zero (`int(float)`); leaves for large/`inf`/`NaN`."""

    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.FLOAT,)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BoxInt(Op):
    """A new int object (or the cached one) of args[0]'s value: an owned reference."""

    rep: Rep | None = Rep.REF
    type: type | None = int


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BoxFloat(Op):
    rep: Rep | None = Rep.REF
    type: type | None = float


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BoxBool(Op):
    """True or False for a flag: immortal, so nobody's to give up."""

    rep: Rep | None = Rep.REF
    type: type | None = bool


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntBinary(Op):
    """`op` ('add', 'sub', 'mul', ..., 'min', 'max') of two machine ints; out-of-range results leave through `state`."""

    op: str
    checked: bool = True
    wrapping: bool = False
    u32_shift: bool = False
    u32_wrap: bool = False
    rep: Rep | None = Rep.INT

    def attrs(self) -> str:
        if self.wrapping:
            return f'{self.op} wrapping'
        if self.u32_wrap:
            return f'{self.op} u32_wrap'
        if not self.checked:
            return f'{self.op} unchecked u32' if self.u32_shift else f'{self.op} unchecked'
        return self.op


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntAbs(Op):
    """Absolute value of a machine s59 int; leaves on `-2**59` overflow when `checked`."""

    checked: bool = True
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.INT,)

    def attrs(self) -> str:
        return '' if self.checked else 'unchecked'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardNonNull(Op):
    """args[0] (a stackref read from a possibly-unbound local slot) is non-null; else leave through `state`."""

    ARG_REPS = (Rep.REF,)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class UnboxIntIndex(Op):
    """
    Unbox a compact integer index from args[0] when it is exact `cls` (if set, e.g. `enum.IntEnum`) or any plain
    `int` / `int.__index__` subclass (if `cls` is None); else leave through `state`.
    """

    cls: type | None = None
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return class_name(self.cls) if self.cls is not None else 'any'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntUnary(Op):
    """Pure C unary integer op (`neg`, `invert`) on exact `int` REF, handling 64-bit and arbitrary precision."""

    op: str
    rep: Rep | None = Rep.REF
    type: type | None = int

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return self.op


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class FloatNeg(Op):
    """IEEE 754 bit-exact negation of a machine double (sign-bit flip, no constant pool)."""

    rep: Rep | None = Rep.FLOAT

    ARG_REPS = (Rep.FLOAT,)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class FloatAbs(Op):
    """IEEE 754 bit-exact absolute value of a machine double (sign-bit clear, no constant pool)."""

    rep: Rep | None = Rep.FLOAT

    ARG_REPS = (Rep.FLOAT,)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Ord(Op):
    """
    Inline `ord(c)` for 1-char compact `str` or 1-byte `bytes` returning a machine int; leaves on miss. `kind`: which
    of the two `args[0]` is exactly, where the graph has it (a guard before, how the value was made) - the code then
    does not look. It stands on that guard as a guard taken out for being a repeat stands on the first: by coming
    after it. No pass moves an `Ord` (hoisting names the instructions it moves); one that would has `kind` to drop.
    """

    kind: type | None = None
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return self.kind.__name__ if self.kind is not None else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Chr(Op):
    """Inline `chr(i)` returning an immortal ASCII singleton for `0 <= i < 128` (else `PyUnicode_FromOrdinal`/leave)."""

    rep: Rep | None = Rep.REF
    type: type | None = str

    ARG_REPS = (Rep.INT,)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BoolBitop(Op):
    """Bitwise `and` / `or` / `xor` of two machine bools."""

    op: str
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.BOOL, Rep.BOOL)

    def attrs(self) -> str:
        return self.op


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BoolToInt(Op):
    """Zero-extend a machine bool (0 or 1) to an unboxed machine int."""

    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.BOOL,)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntCompareObj(Op):
    """
    Compare two integer-like REF operands (`int` or unmodified `int` subclasses like `enum.IntEnum`). Fast-paths
    compact 30-bit values inline; falls back to pure-C `ll_int_cmp` for 64-bit/arbitrary ints or polymorphic
    `int | IntEnum` with zero deopts; leaves through `state` on non-integer types.
    """

    cond: str
    cls_l: type | None = None
    cls_r: type | None = None
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True
    MEETS_W = True

    def attrs(self) -> str:
        return self.cond


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntBitop(Op):
    """
    Pure C integer bitwise/shift op (`and`, `or`, `xor`, `lshift`, `rshift`) on exact `int` REFs, handling 64-bit and
    arbitrary-precision ints with zero deopts; leaves through `state` on non-int or negative shift.
    """

    op: str
    rep: Rep | None = Rep.REF
    type: type | None = int

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True

    def attrs(self) -> str:
        return self.op


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntArithObj(Op):
    """
    Pure C integer arithmetic (`add`, `sub`, `mul`, `floordiv`, `mod`) on exact `int` REFs, handling 64-bit and
    arbitrary-precision ints with zero deopts; leaves through `state` on non-int or ZeroDivisionError.
    """

    op: str
    rep: Rep | None = Rep.REF
    type: type | None = int

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True

    def attrs(self) -> str:
        return self.op


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntBitLength(Op):
    """Pure C `int.bit_length()` returning an unboxed compact machine int (`unboxed=True` takes `Rep.INT`)."""

    unboxed: bool = False
    rep: Rep | None = Rep.INT

    LEAVES = True

    def attrs(self) -> str:
        return 'i64' if self.unboxed else 'obj'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntBitCount(Op):
    """Pure C `int.bit_count()` returning an unboxed compact machine int (`unboxed=True` takes `Rep.INT`)."""

    unboxed: bool = False
    rep: Rep | None = Rep.INT

    LEAVES = True

    def attrs(self) -> str:
        return 'i64' if self.unboxed else 'obj'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntMask(Op):
    """Pure C `args[0] & mask` for exact `int` `REF` and `0 <= mask < 2**59`, returning unboxed `Rep.INT`."""

    mask: int
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return hex(self.mask)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntWideChain(Op):
    """
    Fused integer arithmetic chain that may temporarily exceed signed 59-bit `Rep.INT`:
    - `mode == 'wrap_u64'`: chain of `{add, sub, mul, lshift, and, or, xor}` ending in non-negative `and` mask
      (exact wrapping 64-bit arithmetic, zero overflow checks, zero cold path; returns s59 `Rep.INT`).
    - `mode == 'wide_i128'`: chain starting with `{mul, add, sub, lshift}` followed by `{add, sub, or, xor, rshift}`
      ending in `mod`, `and` (after `rshift`), or `rshift` (hot `s59` fast path + cold 2-word `i128` path, or
      direct 2-word `i128` when `always_wide=True`; returns s59 `Rep.INT`).
    - `mode == 'exact_i64'`: chain of `{lshift, rshift, and, or, xor, add, sub}` producing an exact signed 64-bit
      `int64_t` (guarded against signed 64-bit overflow / out-of-range shift). Verifier-confined to feed only
      `BoxInt`, `MaterializeLocal`, `FrameState.pending`/`stack`, `IntWideChain(wrap_u64)`, or confined `Phi`s.

    `steps`: tuple of `(op_name, arg_index_or_neg1, reversed_flag, const_i64_or_none)`; `args[0]` is the initial
    `Rep.INT` accumulator and any `arg_index >= 0` selects a `Rep.INT` operand from `args`.
    """

    mode: str
    steps: tuple[tuple[str, int, bool, int | None], ...]
    always_wide: bool = False
    can_leave: bool = True
    rep: Rep | None = Rep.INT

    SCRATCH = 2

    def attrs(self) -> str:
        ops_s = ','.join(s[0] for s in self.steps)
        extra = ' wide' if self.always_wide else ''
        if not self.can_leave:
            extra += ' unchecked'
        return f'{self.mode} [{ops_s}]{extra}'


def is_exact_i64_val(v: Value) -> bool:
    """True when `v` is (or may transitively carry through `Phi`s) a full signed 64-bit `exact_i64` value."""

    if isinstance(v, IntWideChain):
        return v.mode == 'exact_i64'
    if not isinstance(v, Phi):
        return False
    seen: set[Value] = {v}
    work: list[Value] = list(v.incoming)
    while work:
        cur = work.pop()
        if isinstance(cur, IntWideChain) and cur.mode == 'exact_i64':
            return True
        if isinstance(cur, Phi) and cur not in seen:
            seen.add(cur)
            work.extend(cur.incoming)
    return False


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class SetAdd(Op):
    """Pure C `set.add(key)` on an exact `set` and pure key (`REF` or s59 `INT`); leaves on non-pure or contention."""

    key_type: type | None = None

    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class SetDiscard(Op):
    """
    Pure C `set.discard(key)` on an exact `set` and pure key (`REF` or s59 `INT`); returns removed owned element
    (or `NULL` stackref on miss) so the caller releases it outside the lock. Leaves on non-pure or contention.
    """

    key_type: type | None = None
    rep: Rep | None = Rep.REF

    LEAVES = True
    SCRATCH = 1


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class SetBinop(Op):
    """
    Pure C set algebra (`or`, `and`, `sub`, `xor` on exact `set`/`frozenset`, and `ior`, `iand`, `isub`, `ixor` on
    exact `set`) of NO_FINALIZER pure built-in keys (`int`, `str`, `bytes`, `bool`, `None`); leaves through `state`
    otherwise.
    """

    op: str
    rep: Rep | None = Rep.REF
    type: type | None = set

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True

    def attrs(self) -> str:
        return self.op


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class SetIorSub(Op):
    """
    Fused zero-allocation `args[0] |= args[1] - args[2]` on exact `set`s of pure keys; returns owned `args[0]`.
    Leaves through `state` (`sub.state`) without mutating `args[0]` on non-pure keys or contention.
    """

    rep: Rep | None = Rep.REF
    type: type | None = set

    ARG_REPS = (Rep.REF, Rep.REF, Rep.REF)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class SetAndLen(Op):
    """Fused zero-allocation `len(args[0] & args[1])` on exact `set`s of pure keys; leaves through `state` otherwise."""

    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class SetIsDisjoint(Op):
    """
    Pure C `set`/`frozenset.isdisjoint(other)` in O(min(|a|, |b|)) using cached hashes; leaves through `state`
    if either operand is not an exact thread-owned `set`/`frozenset` or has a non-pure key.
    """

    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class SetCompare(Op):
    """
    Pure C `set`/`frozenset` comparison (`le`, `lt`, `eq`, `ne`, plus `issubset`/`issuperset`) on exact
    `set`/`frozenset` of pure keys using cached hashes; leaves through `state` otherwise.
    """

    cond: str
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True

    def attrs(self) -> str:
        return self.cond


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ListRepeat(Op):
    """Pure C `list * n` on an exact `list` and machine int `n`; leaves through `state` on OOM/contention."""

    rep: Rep | None = Rep.REF
    type: type | None = list

    ARG_REPS = (Rep.REF, Rep.INT)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class FloatBinary(Op):
    """`op` ('add', 'sub', 'mul', 'div', 'pow', 'min', 'max') of two doubles; div-by-zero/pow leave through `state`."""

    op: str
    rep: Rep | None = Rep.FLOAT

    def attrs(self) -> str:
        return self.op


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class FloatSqrt(Op):
    """Hardware IEEE-754 double square root (`sqrtsd`/`fsqrt`); leaves to `math.sqrt` for `x < 0` or `NaN`."""

    rep: Rep | None = Rep.FLOAT

    ARG_REPS = (Rep.FLOAT,)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class FloatTrig(Op):
    """Direct libm IEEE-754 double trig (`sin`/`cos`); leaves to `math.<op>` for `+-inf` or `NaN`."""

    op: str
    rep: Rep | None = Rep.FLOAT

    ARG_REPS = (Rep.FLOAT,)
    LEAVES = True

    def attrs(self) -> str:
        return self.op


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntCompare(Op):
    """`cond` ('lt', 'le', 'eq', 'ne', 'gt', 'ge') of two machine ints."""

    cond: str
    rep: Rep | None = Rep.BOOL

    def attrs(self) -> str:
        return self.cond


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StrEqual(Op):
    """
    Whether two exact strs are equal - `negate`: are not - as a flag: `==` and `!=` where both operands are known
    to be strs (CPython's COMPARE_OP_STR). The runtime's comparison is C that runs nothing, makes nothing and cannot
    fail, so the operands stay where they are, no bool is made, and a branch on the result is a branch on the flag.
    """

    negate: bool = False
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF, Rep.REF)
    MEETS_W = True

    def attrs(self) -> str:
        return 'ne' if self.negate else 'eq'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StrSlice(Op):
    """
    `args[0][args[1]:args[2]]`: exact `str` sliced by two machine ints (step 1). Allocates no `PySliceObject` and
    runs no Python; leaves nothing except OOM.
    """

    rep: Rep | None = Rep.REF
    type: type | None = str

    ARG_REPS = (Rep.REF, Rep.INT, Rep.INT)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StrConcat(Op):
    """Concatenation of 2..16 exact `str`s via `ll_str_concat2`/`3`/`ll_str_join_arr`. Pure C; runs no Python."""

    rep: Rep | None = Rep.REF
    type: type | None = str


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntToStr(Op):
    """Exact `int` (boxed `Rep.REF` or unboxed `Rep.INT`) -> decimal `str` via `ll_i64_to_str`/`ll_int_to_str`."""

    rep: Rep | None = Rep.REF
    type: type | None = str


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BytesConcat(Op):
    """Concatenation of 2..16 exact `bytes` via `ll_bytes_concat`/`concat3`/`join_arr`. Pure C; runs no Python."""

    rep: Rep | None = Rep.REF
    type: type | None = bytes


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BytesSlice(Op):
    """
    `args[0][args[1]:args[2]]` for exact `bytes` and machine ints (step 1); `none_mask` bits: 1=start is None,
    2=stop is None. Allocates no `PySliceObject` and runs no Python.
    """

    none_mask: int = 0
    rep: Rep | None = Rep.REF
    type: type | None = bytes

    ARG_REPS = (Rep.REF, Rep.INT, Rep.INT)

    def attrs(self) -> str:
        return f'mask={self.none_mask}' if self.none_mask else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ByteArrayExtend(Op):
    """In-place `args[0] += args[1]` for exact `bytearray` and exact `bytes` via `ll_bytearray_iadd_bytes`."""

    rep: Rep | None = None

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ByteArrayNew(Op):
    """Allocate a zero-initialized `bytearray` of length `args[0]` (`Rep.INT`) via `ll_bytearray_new_zero`."""

    rep: Rep | None = Rep.REF
    type: type | None = bytearray

    ARG_REPS = (Rep.INT,)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BytesNew(Op):
    """Allocate a zero-initialized `bytes` of length `args[0]` (`Rep.INT`) via `ll_bytes_new_zero`."""

    rep: Rep | None = Rep.REF
    type: type | None = bytes

    ARG_REPS = (Rep.INT,)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ByteArrayExtendZero(Op):
    """In-place grow exact `bytearray` `args[0]` by `args[1]` (`Rep.INT`) zero bytes via `ll_bytearray_extend_zero`."""

    rep: Rep | None = None

    ARG_REPS = (Rep.REF, Rep.INT)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BytesToInt(Op):
    """
    Unsigned `int.from_bytes(args[0], 'big'|'little')` for exact `bytes`: inline fast path for `0 <= len <= 7`
    returning an unboxed `Rep.INT`, leaving through `state` on `len >= 8`. Runs no Python.
    """

    big_endian: bool = True
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return 'big' if self.big_endian else 'little'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BytesSliceToInt(Op):
    """
    Fused `int.from_bytes(args[0][args[1]:args[2]], 'big'|'little')` for exact `bytes`: reads `0..7` bytes directly
    from the source `bytes` buffer with zero slice allocation and zero `PyLong` boxing; leaves on `cnt >= 8`.
    """

    big_endian: bool = True
    none_mask: int = 0
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF, Rep.INT, Rep.INT)
    LEAVES = True

    def attrs(self) -> str:
        en = 'big' if self.big_endian else 'little'
        return f'{en} mask={self.none_mask}' if self.none_mask else en


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StructPack(Op):
    """
    Specialized constant-format `struct.pack` / `Struct.pack`: validates and packs scalar fields (`args[0..k-1]`)
    into a stack buffer and returns a fresh exact `bytes` object via `PyBytes_FromStringAndSize`. Leaves through
    `state` on range/type/float-overflow error. Runs no Python.
    """

    plan: StructPlan
    checked_mask: int = 0xFF
    rep: Rep | None = Rep.REF
    type: type | None = bytes

    LEAVES = True
    SCRATCH = 9  # 64B packed byte buffer + 8B scalar unbox slot

    def attrs(self) -> str:
        fs = ','.join(f'{">" if f.big_endian else "<"}{f.kind}@{f.offset}' for f in self.plan.fields)
        return f'{self.plan.size}B [{fs}]' + (' unchecked' if self.checked_mask == 0 else '')


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StructPackInto(Op):
    """
    Specialized constant-format `struct.pack_into` / `Struct.pack_into` into exact `bytearray` `args[0]` at
    `Rep.INT` offset `args[1]` with scalar field values `args[2..k+1]`. Packs into a stack buffer first (zero
    mutation on range/type error), then writes atomically under the free-threaded `bytearray` lock. Runs no Python.
    """

    plan: StructPlan
    checked_mask: int = 0xFF
    non_neg: bool = False
    rep: Rep | None = None

    LEAVES = True
    SCRATCH = 9  # 64B packed byte buffer + 8B scalar unbox slot

    def attrs(self) -> str:
        fs = ','.join(f'{">" if f.big_endian else "<"}{f.kind}@{f.offset}' for f in self.plan.fields)
        uc = ' unchecked' if self.checked_mask == 0 else ''
        nn = ' >=0' if self.non_neg else ''
        return f'{self.plan.size}B [{fs}]{uc}{nn}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StructCheckOffset(Op):
    """
    Validate exact `bytes` `args[0]` length and `Rep.INT` offset `args[1]` for a `size`-byte struct unpack
    (`exact=True`: requires `len(buf) == size` and returns `0`; `exact=False`: adjusts negative offset and checks
    `0 <= off <= len(buf) - size`). Leaves through `state` on out-of-bounds. Runs no Python.
    """

    size: int
    exact: bool = False
    non_neg: bool = False
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF, Rep.INT)
    LEAVES = True

    def attrs(self) -> str:
        ex = ' exact' if self.exact else ''
        nn = ' >=0' if self.non_neg else ''
        return f'{self.size}B{ex}{nn}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StructUnpackBytes(Op):
    """
    Lock-free scalar read of one field (`kind` at `+offset`, optional big-endian byte swap) from exact immutable
    `bytes` `args[0]` at validated non-negative offset `args[1]` (produced by `StructCheckOffset`). Only `'i64'`
    and `'u64'` can leave through `state` (when outside signed 59-bit `Rep.INT`). Runs no Python.
    """

    offset: int
    kind: str
    big_endian: bool = False
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF, Rep.INT)

    def attrs(self) -> str:
        en = '>' if self.big_endian else '<'
        return f'{en}{self.kind}@{self.offset}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StructUnpackByteArray(Op):
    """
    Free-threaded single-field scalar unpack from exact `bytearray` `args[0]` at `Rep.INT` offset `args[1]`
    (`total_size` bounds-checked atomically under the `bytearray` lock, reading `kind` at `+offset`). Optional
    hoisted `args[2]` (`ArrayBuf(typecode='ba')`) and `args[3]` (`ArrayLen`) provide a loop-hoisted direct buffer
    fast path. Leaves through `state` on out-of-bounds or >59-bit `i64`/`u64`. Runs no Python.
    """

    total_size: int
    offset: int
    kind: str
    big_endian: bool = False
    exact: bool = False
    non_neg: bool = False
    rep: Rep | None = Rep.INT

    LEAVES = True
    SCRATCH = 1  # 8B scalar output slot

    def attrs(self) -> str:
        en = '>' if self.big_endian else '<'
        ex = ' exact' if self.exact else ''
        return f'{self.total_size}B {en}{self.kind}@{self.offset}{ex}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StrOrdItem(Op):
    """
    Fused `ord(args[0][args[1]])` for exact `str` and a machine int: returns the Unicode codepoint (`0..0x10FFFF`)
    as an unboxed `Rep.INT` with zero 1-char string lookup or allocation; leaves through `state` on out-of-bounds.
    """

    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF, Rep.INT)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class TupleIntItem(Op):
    """
    Fused `UnboxInt(Item(tuple, args[0], args[1]))` for a constant non-empty `tuple` of compact s59 `int`s: lowers
    directly to a compile-owned static `int64_t[]` table load with zero `PyObject*` deref, type check, or 2-digit
    unbox branch. `AnalyzeIntRanges` sets `non_neg=True` when `idx >= 0` and `checked=False` (`state=None`) when
    `0 <= idx < len(tup)`.
    """

    checked: bool = True
    non_neg: bool = False
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF, Rep.INT)
    MEETS = True

    def attrs(self) -> str:
        parts: list[str] = []
        if not self.checked:
            parts.append('unchecked')
        elif self.non_neg:
            parts.append('non_neg')
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class TupleFloatItem(Op):
    """
    Fused `UnboxFloat(Item(tuple, args[0], args[1]))` for a constant non-empty `tuple` of `float`s: lowers directly to
    a compile-owned static `double[]` table load with zero `PyObject*` deref or type check. `AnalyzeIntRanges` sets
    `non_neg=True` when `idx >= 0` and `checked=False` (`state=None`) when `0 <= idx < len(tup)`.
    """

    checked: bool = True
    non_neg: bool = False
    rep: Rep | None = Rep.FLOAT

    ARG_REPS = (Rep.REF, Rep.INT)
    MEETS = True

    def attrs(self) -> str:
        parts: list[str] = []
        if not self.checked:
            parts.append('unchecked')
        elif self.non_neg:
            parts.append('non_neg')
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BuildIntList(Op):
    """
    Function-private unboxed `list[int]` or `list[float]` (`is_float=True`) buffer (`RawIntListHdr`: data(8),
    len(8), cap(8), inline_buf[64](512), 536B stack-resident, spilling to `PyMem_Malloc` above 64 elements).
    `slot` is the primary buffer slot; if `alt_slot >= 0`, `args[0]` is the previous handle (`Phi` or `Null`) and
    the buffer ping-pongs between `slot` and `alt_slot` so a live outer-loop local survives construction of the
    next iteration's list. When `repeat=False`, remaining args are up to 64 initial unboxed elements (`Rep.FLOAT`
    if `is_float` else `Rep.INT`). When `repeat=True`, remaining args are `(fill_val, count)` and `state` is
    required so huge/OOM repeat counts leave cleanly to CPython.
    """

    slot: int
    alt_slot: int = -1
    is_float: bool = False
    repeat: bool = False
    rep: Rep | None = Rep.REF
    type: type | None = list

    def attrs(self) -> str:
        kind = 'float ' if self.is_float else ''
        sl = f'slot={self.slot}/{self.alt_slot}' if self.alt_slot >= 0 else f'slot={self.slot}'
        if self.repeat:
            return f'{kind}{sl} repeat'
        n_init = len(self.args) - (1 if self.alt_slot >= 0 else 0)
        return f'{kind}{sl} init={n_init}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntListAppend(Op):
    """Append unboxed `Rep.INT` (or `Rep.FLOAT` if `is_float`) `args[1]` to private `RawIntList` `args[0]`."""

    is_float: bool = False
    rep: Rep | None = None

    def attrs(self) -> str:
        return 'float' if self.is_float else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntListItem(Op):
    """
    Read unboxed `Rep.INT` (or `Rep.FLOAT` if `is_float`) element `args[1]` from private `RawIntList` `args[0]`.
    Leaves through `state` on out-of-bounds unless `checked=False`. `non_neg=True` elides negative-index adjustment.
    """

    checked: bool = True
    non_neg: bool = False
    is_float: bool = False
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF, Rep.INT)

    def attrs(self) -> str:
        parts: list[str] = []
        if self.is_float:
            parts.append('float')
        if not self.checked:
            parts.append('unchecked')
        elif self.non_neg:
            parts.append('non_neg')
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntListStore(Op):
    """
    Write unboxed `Rep.INT` (or `Rep.FLOAT` if `is_float`) `args[2]` into private `RawIntList` `args[0]` at index
    `args[1]`. Leaves through `state` on OOB unless `checked=False`. `non_neg=True` elides negative adjustment.
    """

    checked: bool = True
    non_neg: bool = False
    is_float: bool = False
    rep: Rep | None = None

    def attrs(self) -> str:
        parts: list[str] = []
        if self.is_float:
            parts.append('float')
        if not self.checked:
            parts.append('unchecked')
        elif self.non_neg:
            parts.append('non_neg')
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntListLen(Op):
    """Read `len` of private `RawIntList` `args[0]` directly from its header as `Rep.INT`."""

    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF,)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntListPop(Op):
    """Pop and return the last element of private `RawIntList` `args[0]`; leaves through `state` when empty."""

    is_float: bool = False
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return 'float' if self.is_float else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntListReduce(Op):
    """
    Reduce private `RawIntList` `args[0]` via `'sum'` (int only; leaves on s59 overflow), `'min'`, or `'max'`
    (int or IEEE-754 float; leaves when empty).
    """

    kind: str
    is_float: bool = False
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return f'{self.kind} float' if self.is_float else self.kind


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IntListCheckLen(Op):
    """Guard `len(args[0]) == size` on private `RawIntList` `args[0]`; leaves through `state` on mismatch."""

    size: int
    rep: Rep | None = None

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return str(self.size)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BytesEqual(Op):
    """Whether two exact `bytes` objects are equal (`negate`: not equal). Pure C; runs no Python."""

    negate: bool = False
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF, Rep.REF)

    def attrs(self) -> str:
        return 'ne' if self.negate else 'eq'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class TupleEqual(Op):
    """
    Whether two exact `tuple` objects are equal (`negate`: not equal) when elements support pure C equality;
    leaves through `state` on any uncertain element comparison. Runs no Python.
    """

    negate: bool = False
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True

    def attrs(self) -> str:
        return 'ne' if self.negate else 'eq'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Tuple2Eq(Op):
    """
    Whether virtual 2-tuple `(args[0], args[1])` equals exact `tuple` `args[2]` (`negate`: not equal),
    eliminating `BuildTuple 2` allocation. Leaves through `state` on uncertain element comparison.
    """

    negate: bool = False
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF, Rep.REF, Rep.REF)
    LEAVES = True

    def attrs(self) -> str:
        return 'ne' if self.negate else 'eq'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class TupleCompare(Op):
    """
    Lexicographic ordering comparison (`lt`, `le`, `gt`, `ge`) of exact `tuple`s or virtual 2/3-tuple element packs
    (`left_n`/`right_n`: 0 = tuple object, >0 = unpacked elements of a virtual tuple). Leaves through `state` on
    unsupported element types or big ints. Runs no Python.
    """

    op: str
    left_n: int = 0
    right_n: int = 0
    rep: Rep | None = Rep.BOOL

    LEAVES = True

    def attrs(self) -> str:
        if self.left_n or self.right_n:
            return f'{self.op} {self.left_n}:{self.right_n}'
        return self.op


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class PolyEq(Op):
    """
    Fast pure-C polymorphic `==` / `!=` on general objects (`mode`: `'obj'`, `'str'`, `'none'`, `'empty_list'`,
    `'empty_dict'`). Handles core builtins & identity-eq types with zero allocations and leaves cleanly via `state`
    on uncertain comparisons (custom `__eq__`, non-empty same-container, `int == float`, etc.). Runs no Python.
    """

    mode: str = 'obj'
    negate: bool = False
    rep: Rep | None = Rep.BOOL

    LEAVES = True

    def attrs(self) -> str:
        return f'{self.mode} {"ne" if self.negate else "eq"}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ListSlice(Op):
    """
    `args[0][args[1]:args[2]]` for an exact `list` and machine ints (`none_mask`: bit 0 = start None, bit 1 = stop
    None). Pure C; runs no Python.
    """

    none_mask: int = 0
    rep: Rep | None = Rep.REF
    type: type | None = list

    ARG_REPS = (Rep.REF, Rep.INT, Rep.INT)

    def attrs(self) -> str:
        return f'mask={self.none_mask}' if self.none_mask else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ListSliceStep(Op):
    """
    `args[0][args[1]:args[2]:args[3]]` for an exact `list` and machine ints (`none_mask`: bit 0 = start None,
    bit 1 = stop None). Leaves through `state` on `step == 0` or lock contention.
    """

    none_mask: int = 0
    rep: Rep | None = Rep.REF
    type: type | None = list

    ARG_REPS = (Rep.REF, Rep.INT, Rep.INT, Rep.INT)
    LEAVES = True

    def attrs(self) -> str:
        return f'mask={self.none_mask}' if self.none_mask else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StoreListSlice(Op):
    """
    `args[0][args[1]:args[2]] = args[3]` for an exact `list`, machine ints (`none_mask`: bit 0 = start None,
    bit 1 = stop None), and a `list`/`tuple` value of matching slice length. Leaves through `state` otherwise.
    """

    none_mask: int = 0
    rep: Rep | None = None

    ARG_REPS = (Rep.REF, Rep.INT, Rep.INT, Rep.REF)
    LEAVES = True

    def attrs(self) -> str:
        return f'mask={self.none_mask}' if self.none_mask else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ListReversePrefix(Op):
    """
    Fused `args[0][:k+1] = args[0][k::-1]`: reverses `args[0][0..k]` in place when `0 <= k < len(args[0])`
    (zero allocation, zero refcounts). Leaves through `state` otherwise.
    """

    rep: Rep | None = None

    ARG_REPS = (Rep.REF, Rep.INT)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Truth(Op):
    """
    Whether args[0] - exactly a `kind`, by a guard before it - is true, read where its type keeps the answer: a
    list's, a tuple's, a str's, a dict's size; an int's sign (CPython's TO_BOOL_LIST, _STR, _INT, and the two it
    has no form of). Nothing is called, and the operand stays where it is.
    """

    kind: type = object
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF,)

    def attrs(self) -> str:
        return self.kind.__name__


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Item(Op):
    """
    `args[0][args[1]]`: args[0] exactly a `kind` - a tuple, a list, a str - by a guard before it, args[1] a machine
    int, counted from the end where negative (CPython's BINARY_OP_SUBSCR_TUPLE_INT, _LIST_INT, _STR_INT). When
    `kind is list`, optional `args[2]` (`ArrayBuf('list')`) and `args[3]` (`ArrayLen`) provide a locked/unique
    loop- or block-hoisted `ob_item` buffer and length. A new reference to the item. Where there is none to be had
    this way - the index out of range, a list another thread is changing - the code leaves through `state`, and the
    interpreter answers: the item, or the type's IndexError. Nothing runs.
    """

    kind: type = object
    borrowed: bool = False
    non_neg: bool = False
    landing: Landing | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    rep: Rep | None = Rep.REF

    LEAVES = True
    MEETS = True

    def attrs(self) -> str:
        parts = [self.kind.__name__]
        if self.borrowed:
            parts.append('borrowed')
        if self.non_neg:
            parts.append('non_neg')
        return ' '.join(parts) + (f' or land in {self.landing.entry.name}' if self.landing is not None else '')


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BytesItem(Op):
    """
    `args[0][args[1]]` for exact `bytes` and a machine int: returns the byte `0..255` as an unboxed machine int
    (zero boxing), or leaves through `state` (or lands on `landing`) on out-of-bounds. `AnalyzeIntRanges` sets
    `non_neg=True` when `idx >= 0` and `checked=False` (`state=None`) when `0 <= idx < len(b)` is proven.
    """

    checked: bool = True
    non_neg: bool = False
    landing: Landing | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF, Rep.INT)

    def attrs(self) -> str:
        parts: list[str] = []
        if not self.checked:
            parts.append('unchecked')
        elif self.non_neg:
            parts.append('non_neg')
        if self.landing is not None:
            parts.append(f'or land in {self.landing.entry.name}')
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ByteArrayItem(Op):
    """
    `args[0][args[1]]` for exact `bytearray` and a machine int: free-threaded inline byte load returning `0..255`
    as an unboxed machine int, or leaves through `state` (or lands on `landing`) on out-of-bounds. Optional hoisted
    args `[2, 3]` carry `(ArrayBuf('ba'), ArrayLen)`.
    """

    landing: Landing | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    rep: Rep | None = Rep.INT

    LEAVES = True

    def attrs(self) -> str:
        return f'or land in {self.landing.entry.name}' if self.landing is not None else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StoreByteArrayItem(Op):
    """
    `args[0][args[1]] = args[2]` for exact `bytearray`, machine int index, and machine int byte value `0..255`:
    free-threaded inline byte store, or leaves through `state` on out-of-bounds or out-of-range byte value. Optional
    hoisted args `[3, 4]` carry `(ArrayBuf('ba'), ArrayLen)`.
    """

    val_fits: int = 0  # bit 0: 0..255 (from `AnalyzeIntRanges`)
    rep: Rep | None = None

    LEAVES = True

    def attrs(self) -> str:
        return f'fits={self.val_fits}' if self.val_fits else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ByteArraySlice(Op):
    """
    `args[0][args[1]:args[2]]` for exact `bytearray` and machine ints (`none_mask`: bit 0 = start is None,
    bit 1 = stop is None). Leaves through `state` on OOM/unavailable layout.
    """

    none_mask: int = 0
    rep: Rep | None = Rep.REF
    type: type | None = bytearray

    ARG_REPS = (Rep.REF, Rep.INT, Rep.INT)
    LEAVES = True

    def attrs(self) -> str:
        return f'mask={self.none_mask}' if self.none_mask else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StrRepeat(Op):
    """`args[0] * args[1]` for exact `str` and machine int `n`; leaves through `state` on OverflowError/OOM."""

    rep: Rep | None = Rep.REF
    type: type | None = str

    ARG_REPS = (Rep.REF, Rep.INT)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class TupleSlice(Op):
    """
    `args[0][args[1]:args[2]]` for exact `tuple` and machine ints (`none_mask`: bit 0 = start is None,
    bit 1 = stop is None). Leaves through `state` on OOM.
    """

    none_mask: int = 0
    rep: Rep | None = Rep.REF
    type: type | None = tuple

    ARG_REPS = (Rep.REF, Rep.INT, Rep.INT)
    LEAVES = True

    def attrs(self) -> str:
        return f'mask={self.none_mask}' if self.none_mask else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class TupleConcat(Op):
    """`args[0] + args[1]` for two exact `tuple`s; leaves through `state` on OverflowError/OOM."""

    rep: Rep | None = Rep.REF
    type: type | None = tuple

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ListToTuple(Op):
    """`INTRINSIC_LIST_TO_TUPLE` (`CALL_INTRINSIC_1 6`) for exact `list`; leaves through `state` on OOM."""

    rep: Rep | None = Rep.REF
    type: type | None = tuple

    ARG_REPS = (Rep.REF,)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class TupleSplice(Op):
    """
    Single-allocation tuple builder fusing `(*t[:i], v, *t[i+1:])`, `(*t, x)`, `t[:i] + t[i+1:]`, etc.
    Each entry in `kinds` (1..8 parts) encodes one part:
      - `-1`: single item (`args` consumes 1 `Rep.REF`)
      - `-2`: whole exact `tuple` (`args` consumes 1 `Rep.REF`)
      - `0..3`: exact `tuple` slice with `none_mask=kind` (`args` consumes `(Rep.REF, Rep.INT, Rep.INT)`)
    Borrows all arguments; leaves through `state` on OverflowError/OOM.
    """

    kinds: tuple[int, ...] = ()
    rep: Rep | None = Rep.REF
    type: type | None = tuple

    LEAVES = True
    SCRATCH = 32  # up to 8 parts * 4 qwords

    def attrs(self) -> str:
        return f'kinds={list(self.kinds)}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ArrayBuf(Op):
    """
    Raw C buffer pointer (`ob_item` / `ob_start`) of a guarded `array.array`, `bytearray`, or `list` `args[0]` when
    uncontended/thread-unique (or locked via `lock_slot >= 0`) and matching `typecode` (`'d'`, `'i'`, `'ba'`, or
    `'list'`), else `0`. Pure within a non-clobbering loop/span that cannot resize the container. When `check_type`
    is True, also verifies exact type (returning `0` on mismatch with zero deopt).
    """

    typecode: str
    fmt: str = ''
    lock_slot: int = -1
    check_type: bool = False
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF,)

    def attrs(self) -> str:
        parts = [repr(self.typecode)]
        if self.fmt:
            parts.append(f'fmt={self.fmt!r}')
        if self.lock_slot >= 0:
            parts.append(f'lock={self.lock_slot}')
        if self.check_type:
            parts.append('check_type')
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ObjectLock(Op):
    """
    Acquire a non-blocking `ob_mutex` try-lock on `args[0]` (`Rep.REF`) into `array_lock_slot(slot)` so loop-hoisted
    `LoadField`s on `args[0]` are strictly linearizable across concurrent threads (released by paired `ArrayUnlock`
    on normal loop exits / returns and by `emit_unlock_all_array_locks()` on any deopt / exception leave).
    When `check_no_dict` is True (for inline managed-dict fields), verifies `managed_dict == NULL` under the lock
    because mutations to an already-materialized `__dict__` lock `dict->ob_mutex` rather than `owner->ob_mutex`.
    Leaves cleanly to `state` if contended or if `managed_dict != NULL`.
    """

    slot: int
    check_no_dict: bool = False
    rep: Rep | None = None

    ARG_REPS = (Rep.REF,)

    def attrs(self) -> str:
        s = str(self.slot)
        return f'{s} no_dict' if self.check_no_dict else s


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ArrayUnlock(Op):
    """Release optional `ob_mutex` lock recorded in `lock_slot` by a preheader `ArrayBuf` or `ObjectLock`."""

    slot: int
    rep: Rep | None = None

    ARG_REPS = ()

    def attrs(self) -> str:
        return str(self.slot)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ArrayCacheLoad(Op):
    """
    Populate/refresh reloadable stack-resident `ArrayCache` slots (`{buf, eff_len, locked_arr}`) for loops that
    contain clobbering ops (calls/generics/leaves). `args` are the distinct owner/array `Rep.REF` operands;
    `owner_classes[i]` is the expected slotted class for `args[i]` (or `None` when `args[i]` is a direct
    `array.array`); each `specs` entry is `(cache_slot, arg_idx, field_off, tc_ord)` (`field_off == -1` for direct
    `array.array`). Never raises or deopts; mismatches store `(0, 0)` so consumers fall back cleanly.
    """

    owner_classes: tuple[type | None, ...]
    specs: tuple[tuple[int, int, int, int], ...]
    rep: Rep | None = None

    def attrs(self) -> str:
        return ' '.join(f's{s}=a{a}{f"+{off}" if off >= 0 else ""}:{chr(tc)}' for s, a, off, tc in self.specs)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ArrayCacheSuspend(Op):
    """
    Release any MT-locked `ArrayCache` slots in `[lo .. lo + count - 1]` before a clobbering op or on loop exit.
    In ST mode (`cache_buf->any_locked == 0`), executes a single predicted-not-taken branch with zero calls.
    """

    lo: int
    count: int
    rep: Rep | None = None

    ARG_REPS = ()

    def attrs(self) -> str:
        return f'{self.lo}+{self.count}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ArrayLen(Op):
    """
    Effective element count of a guarded `array.array` `args[0]` paired with `ArrayBuf` `args[1]`: returns
    `ob_size` when `args[1] != 0`, else `0` (forcing the cold fallback path without an extra branch).
    """

    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF, Rep.INT)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ArrayDoubleItem(Op):
    """
    `args[0][args[1]]` for `array.array('d'|'f')` and a machine int: returns the element as an unboxed `Rep.FLOAT` via
    an inline uncontended/locked fast path (or loop-hoisted `args[2]=buf, args[3]=eff_len`, or reloadable
    `cache_slot`), falling back to `ll_array_get_double` on contention, format mismatch, negative index, or OOB.
    Runs no Python.
    """

    fmt: str = 'd'
    check_type: bool = False
    cache_slot: int = -1
    field_off: int = -1
    owner_cls: type | None = None
    rep: Rep | None = Rep.FLOAT

    LEAVES = True
    SCRATCH = 1

    def attrs(self) -> str:
        parts: list[str] = []
        if self.fmt != 'd':
            parts.append(f'fmt={self.fmt!r}')
        if self.check_type:
            parts.append('check_type')
        if self.cache_slot >= 0:
            parts.append(f'cache={self.cache_slot}')
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StoreArrayDouble(Op):
    """
    `args[0][args[1]] = args[2]` for `array.array('d'|'f')`, a machine int, and an unboxed `Rep.FLOAT`: writes via an
    inline uncontended/locked fast path (or loop-hoisted `args[3]=buf, args[4]=eff_len`, or reloadable `cache_slot`),
    falling back to `ll_array_set_double` on contention, format mismatch, negative index, or out-of-bounds.
    """

    fmt: str = 'd'
    check_type: bool = False
    cache_slot: int = -1
    field_off: int = -1
    owner_cls: type | None = None

    LEAVES = True

    def attrs(self) -> str:
        parts: list[str] = []
        if self.fmt != 'd':
            parts.append(f'fmt={self.fmt!r}')
        if self.check_type:
            parts.append('check_type')
        if self.cache_slot >= 0:
            parts.append(f'cache={self.cache_slot}')
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ArrayIntItem(Op):
    """
    `args[0][args[1]]` for integer `array.array` and a machine int: returns the element as an unboxed compact
    `Rep.INT` via an inline uncontended/locked fast path (or loop-hoisted `args[2]=buf, args[3]=eff_len`, or
    reloadable `cache_slot`), falling back to `ll_array_get_int` on contention, other formats, overflow, or OOB.
    """

    fmt: str = ''
    check_type: bool = False
    cache_slot: int = -1
    field_off: int = -1
    owner_cls: type | None = None
    rep: Rep | None = Rep.INT

    LEAVES = True
    SCRATCH = 1

    def attrs(self) -> str:
        parts: list[str] = []
        if self.fmt:
            parts.append(f'fmt={self.fmt!r}')
        if self.check_type:
            parts.append('check_type')
        if self.cache_slot >= 0:
            parts.append(f'cache={self.cache_slot}')
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StoreArrayInt(Op):
    """
    `args[0][args[1]] = args[2]` for integer (or `'d'`) `array.array`, a machine int, and a machine int: writes via an
    inline uncontended/locked fast path (or loop-hoisted `args[3]=buf, args[4]=eff_len`, or reloadable `cache_slot`),
    falling back to `ll_array_set_int` on contention, other formats, range overflow, or out-of-bounds.
    `val_fits` bitmask (set by `AnalyzeIntRanges`): 1 = fits u8, 2 = fits u32, 4 = fits i32.
    """

    fmt: str = ''
    val_fits: int = 0
    check_type: bool = False
    cache_slot: int = -1
    field_off: int = -1
    owner_cls: type | None = None

    LEAVES = True

    def attrs(self) -> str:
        parts: list[str] = []
        if self.fmt:
            parts.append(f'fmt={self.fmt!r}')
        if self.check_type:
            parts.append('check_type')
        if self.cache_slot >= 0:
            parts.append(f'cache={self.cache_slot}')
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ArrayAppendInt(Op):
    """
    `args[0].append(args[1])` for an exact `array.array` and a machine int: inline uncontended fast path when
    `ob_exports == 0` and `ob_size < allocated` for `'I'/'q'/'i'/'B'`, falling back to `ll_array_append_int`
    (which resizes via C `array_append` with zero deopts and leaves only on Python exception).
    `val_fits` bitmask (set by `AnalyzeIntRanges`): 1 = fits u8, 2 = fits u32, 4 = fits i32.
    """

    val_fits: int = 0

    ARG_REPS = (Rep.REF, Rep.INT)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ArrayPopInt(Op):
    """
    `args[0].pop()` for an exact `array.array`: returns the popped element as an unboxed `Rep.INT` via an inline
    uncontended fast path when `ob_exports == 0` and `ob_size > 0` for `'I'/'q'/'i'/'B'`, falling back to
    `ll_array_pop_int` (never mutating `args[0]` when leaving on empty/exports/overflow).
    """

    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF,)
    LEAVES = True
    SCRATCH = 1


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ContainsListInt(Op):
    """
    `args[0] in args[1]` (`negate`: `not in`) where `args[0]` is a machine int and `args[1]` is an exact `list`.
    Runs lock-free when thread-unique and under `mutex_trylock` otherwise; leaves through `state` on non-compact ints,
    floats, or custom `__eq__`.
    """

    negate: bool = False
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.INT, Rep.REF)
    LEAVES = True

    def attrs(self) -> str:
        return 'not in' if self.negate else 'in'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ContainsSetInt(Op):
    """
    `args[0] in args[1]` (`negate`: `not in`) where `args[0]` is an s59 machine int and `args[1]` is an exact
    `set` (`frozen=False`) or `frozenset` (`frozen=True`). Zero boxing; leaves on float/custom `__eq__` or contention.
    """

    negate: bool = False
    frozen: bool = False
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.INT, Rep.REF)
    LEAVES = True

    def attrs(self) -> str:
        k = 'frozenset' if self.frozen else 'set'
        return f'{"not in" if self.negate else "in"} {k}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ContainsDictInt(Op):
    """
    `args[0] in args[1]` (`negate`: `not in`) where `args[0]` is an s59 machine int and `args[1]` is an exact
    `dict` (`frozen=False`) or `frozendict` (`frozen=True`). Zero boxing; leaves on float/custom `__eq__`/contention.
    """

    negate: bool = False
    frozen: bool = False
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.INT, Rep.REF)
    LEAVES = True

    def attrs(self) -> str:
        k = 'frozendict' if self.frozen else 'dict'
        return f'{"not in" if self.negate else "in"} {k}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Length(Op):
    """
    `len(args[0])` as an unboxed machine int for built-in sized containers (`kind` known -> one load; None -> fast
    type check in C). Leaves through `state` if not a built-in sized type or length >= 2**30. Runs no Python.
    """

    kind: type | None = None
    rep: Rep | None = Rep.INT

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return self.kind.__name__ if self.kind is not None else 'any'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class DictItem(Op):
    """
    `args[0][args[1]]` where `args[0]` is guarded to be an exact `dict` (or `frozendict` when `frozen=True`) and
    `args[1]` a pure built-in key type. Pure C lookup (no Python `__hash__`/`__eq__`): leaves through `state` on
    uncertain hash collision or on KeyError unless `landing` elides `except KeyError:`.
    """

    landing: Landing | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    key_type: type | None = None
    frozen: bool = False
    rep: Rep | None = Rep.REF

    LEAVES = True

    def attrs(self) -> str:
        parts: list[str] = []
        if self.frozen:
            parts.append('frozen')
        if self.landing is not None:
            parts.append(f'or land in {self.landing.entry.name}')
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class DictGet(Op):
    """
    `args[0].get(args[1], args[2])` where `args[0]` is an exact `dict` (or `frozendict` when `frozen=True`): pure C
    lookup returning a new ref to the found value or `args[2]` on definite miss, leaving through `state` only on
    unsupported key type or hash collision.
    """

    key_type: type | None = None
    frozen: bool = False
    rep: Rep | None = Rep.REF

    LEAVES = True

    def attrs(self) -> str:
        return 'frozen' if self.frozen else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BisectInt(Op):
    """
    Pure free-threaded binary search (`bisect.bisect_right` / `bisect.bisect_left`) on an exact `list` of compact
    `int`s and an unboxed `int` target `x`: `args=(lst, x)` -> unboxed `Rep.INT` insertion index. Leaves cleanly
    through `state` on lock contention or any non-compact-`int` element; runs no Python.
    """

    right: bool = True
    rep: Rep | None = Rep.INT

    LEAVES = True

    def attrs(self) -> str:
        return 'right' if self.right else 'left'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class DictLookupTuple2(Op):
    """
    Zero-allocation 2-tuple-key dict lookup (`mode`: `'get'` -> `args=(d, k0, k1, default)`, `'item'` ->
    `args=(d, k0, k1)`, `'contains'` -> `args=(d, k0, k1)`) lowered via callsite-specialized `@mir_inline`
    `dict_lookup_tuple2_inline` (`exact={'dict_obj', 'k0', 'k1'}`). Leaves through `state` on non-scalar element
    types, big ints, or `KeyError` (`item` mode). Runs no Python.
    """

    mode: str
    frozen: bool = False
    negate: bool = False
    k0_cls: type | None = None
    k1_cls: type | None = None
    rep: Rep | None = Rep.REF

    LEAVES = True

    def attrs(self) -> str:
        t0 = self.k0_cls.__name__ if self.k0_cls is not None else '?'
        t1 = self.k1_cls.__name__ if self.k1_cls is not None else '?'
        return f'{self.mode} {"frozendict" if self.frozen else "dict"} ({t0},{t1})'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class DictPop(Op):
    """
    `args[0].pop(args[1][, args[2]])` on a thread-owned unwatched combined exact `dict` with a pure key: pure C
    probe+delete returning the popped owned value (or a new ref to `args[2]` on definite miss when `has_default`).
    Leaves through `state` on KeyError (no default), watched/split/shared dict, or non-pure key.
    """

    has_default: bool = False
    key_type: type | None = None
    rep: Rep | None = Rep.REF

    LEAVES = True

    def attrs(self) -> str:
        return 'default' if self.has_default else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Contains(Op):
    """
    `args[0] in args[1]` (`negate`: `not in`) for pure C cases (`str in str`, pure key in exact `dict`, `set`, or
    `frozenset`, or polymorphic pure `kind=None`). Runs no Python; leaves through `state` if unsupported or uncertain.
    """

    kind: type | None = None
    negate: bool = False
    key_type: type | None = None
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True
    MEETS_W = True

    def attrs(self) -> str:
        kind = self.kind.__name__ if self.kind is not None else 'any'
        return f'{"not " if self.negate else ""}{kind}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class FloatCompare(Op):
    cond: str
    rep: Rep | None = Rep.BOOL

    def attrs(self) -> str:
        return self.cond


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IsTrue(Op):
    """Whether args[0], which is True or False, is True."""

    rep: Rep | None = Rep.BOOL


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BoolOf(Op):
    """Whether args[0] is True, when it is True or False; anything else leaves through `state`."""

    rep: Rep | None = Rep.BOOL


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BoolNot(Op):
    rep: Rep | None = Rep.BOOL


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IsNone(Op):
    """Whether args[0] refers to None."""

    rep: Rep | None = Rep.BOOL


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IsSame(Op):
    """Whether args[0] and args[1] refer to one object (IS_OP)."""

    rep: Rep | None = Rep.BOOL


# the frame, seen from outside


# calls of builtins


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class TypeOf(Op):
    """`type(x)`: a new reference to the type args[0] is an instance of. Nothing runs."""

    rep: Rep | None = Rep.REF

    ARG_REPS = (Rep.REF,)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class LoadClass(Op):
    """
    Megamorphic `args[0].__class__`: returns `Py_NewRef(Py_TYPE(args[0]))` when `Py_TYPE(args[0])` has plain
    `object.__class__` and generic attribute lookup, else leaves through `state`. Runs no Python.
    """

    rep: Rep | None = Rep.REF
    type: type | None = type

    ARG_REPS = (Rep.REF,)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class LoadTypeName(Op):
    """
    `args[0].__name__` (or `__qualname__`) on a `type` guarded to have metaclass `type` (`PyType_GetName` /
    `PyType_GetQualName`). Returns an owned `str` without Python callbacks.
    """

    qualname: bool = False
    rep: Rep | None = Rep.REF
    type: type | None = str

    ARG_REPS = (Rep.REF,)
    LEAVES = False

    def attrs(self) -> str:
        return '__qualname__' if self.qualname else '__name__'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class MakeBoundMethod(Op):
    """
    Plain-form `LOAD_ATTR` of a Python function method on a guarded instance (or `@classmethod` on its class):
    returns `PyMethod_New(func, args[0])` directly without dict/MRO lookup. Runs no Python.
    """

    func: types.FunctionType = dc.field() | dc.field_options(repr_fn='short')
    rep: Rep | None = Rep.REF
    type: type | None = types.MethodType

    ARG_REPS = (Rep.REF,)

    def attrs(self) -> str:
        return self.func.__qualname__


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IsInstance(Op):
    """
    `isinstance(args[0], args[1])`, as the builtin answers it: at once where the object's type is the very class
    asked about; otherwise by the interpreter's own function - which may run Python (an `__instancecheck__`, a
    `__class__` that is a property) and may raise, so with the frame in order: `instr` is the CALL it is, and an
    error goes where that instruction's errors go.

    `cached`: args[1] is a constant - a class whose metaclass is `type`, or a tuple of such. What the answer is then
    hangs on the object's type as it is and on nothing else, and the site keeps its cached versions inline (docs/87).
    `abc_cached`: args[1] is a constant ABCMeta or guarded typing._SpecialGenericAlias with ABC origin; the site
    caches packed `(abc_counter << 32) | tp_version_tag` words inline.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    cached: bool = False
    abc_cached: bool = False
    exact_types: tuple[type, ...] = ()
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF, Rep.REF)
    MEETS_W = True

    def attrs(self) -> str:
        if self.abc_cached:
            return 'abc-cached'
        return 'cached' if self.cached else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IsSubclass(Op):
    """
    `issubclass(args[0], args[1])`: fast pure-C subtype / ABC-cache check, falling back to `PyObject_IsSubclass`
    on a cold side path when Python `__subclasscheck__` may run or an exception may be raised.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF, Rep.REF)
    MEETS_W = True


# calls
#
# A call is made with the frame in order - the callee may be Python - and the *window* in the frame's slots, as the
# interpreter has it: the callable, its self or NULL, the arguments (`args`, in that order: for the record, and
# for what reads the graph - the frame is where the runtime finds them). Its value is the result, a reference of
# the code's own. An error goes where the CALL's errors go. What follows a call is `CheckBreaker`.


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Call(Op):
    """
    CALL, whatever the callable is: the runtime's call (rt_call_py - a plain function's frame pushed with the
    arguments moved in, anything else through its vectorcall), which takes the window over.
    """

    MEETS = True  # (a function's way - through its direct entry, where it has one - and any other callable's)
    SCRATCH = 2   # out_func / out_self scratch for dynamic frameless call resolution

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    observed: bool = False  # the result is left in the frame as well, where what follows reads it from (the lifter's)
    # CALL_KW: the window's last entry is the tuple of the keyword arguments' names (rt_call_kw_py binds them)
    kw: bool = False
    # Fixed tp_vectorcall address of an immutable C type (e.g. int/float/dict/list/map/enumerate/partial) when self=NULL
    vectorcall: int = 0
    # Hint from static type or Callees profile that this dynamic CALL targets Python functions/bound methods.
    python_call: bool = False
    rep: Rep | None = Rep.REF

    @property
    def window(self) -> int:
        """How many stack entries the window is."""

        return 2 + self.instr.oparg + (1 if self.kw else 0)

    def attrs(self) -> str:
        return (
            f'{self.instr.oparg} @{self.instr.offset}' +
            (' kw' if self.kw else '') +
            (' vc' if self.vectorcall else '')
        )


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class CallGetter(Op):
    """
    Direct protocol/dunder call (`@property` getter, `__getattribute__`, `__getitem__`, `__contains__`,
    `__setitem__`, `__len__`) that was not spliced (docs/55, docs/82, docs/142): `args` are in callee parameter
    order (`[self, ...]`, 1..3 `Rep.REF` values); `window` is how many entries on the caller's Python stack belong
    to `instr`. On the hot path (framed and frameless callers), dispatches directly to `state_addr`'s
    `fast_frameless_entry`; on the cold path, pushes a direct frame through `ll_call_dunder` (or falls back to
    `PyObject_Vectorcall` if `__code__` changed or not plain).
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    func_addr: int
    state_addr: int
    code_addr: int = 0
    window: int = 1
    result_kind: str = ''  # '' | 'push_null' | 'discard' | 'bool' | 'bool_not' | 'len'
    getattr_hook: bool = False  # LOAD_ATTR __getattribute__ with __getattr__ fallback on AttributeError
    getattr_addr: int = 0  # pre-call __getattr__ descriptor address when getattr_hook is True
    observed: bool = False  # the result is left in the frame as well (the lifter's)
    rep: Rep | None = Rep.REF

    MEETS = True
    MEETS_W = True
    SCRATCH = 3

    def attrs(self) -> str:
        rk = f' {self.result_kind}' if self.result_kind else ''
        gh = ' getattr_hook' if self.getattr_hook else ''
        return f'@{self.instr.offset}{rk}{gh}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class CallKnown(Call):
    """
    CALL at a site that has settled on one function (paal.sites.calls.KnownCall): where the callable is a function
    running the code at `code_addr`, its frame is pushed through that code's runtime state (`state_addr`) - no
    dispatch, no lookup. `exact`: the arguments are exactly the parameters, given a self slot filled or empty as
    `has_self` says (the plan's `expected_self`); otherwise trailing parameters are left to their defaults, bound
    by the runtime. Any other callable is the call it would have been (`Call`).

    What the graph knows already is not asked again: `is_function` - the callable is a constant that is a function
    (its code is still read: `__code__` can be assigned); `self_known` - the self slot is as `has_self` says.
    """

    code_addr: int
    state_addr: int
    exact: bool
    has_self: bool = False
    is_function: bool = False
    self_known: bool = False
    is_generator: bool = False
    await_coro: bool = False
    unboxed_sig: int = 0
    # Candidate `UNBOXED_RET_MULTI` signature & shape attached during lifting for PEA-driven commit.
    ret_ub_sig: int = 0
    ret_shape: UnboxedRetShape | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    MEETS = True

    def attrs(self) -> str:
        tag = ' await_coro' if self.await_coro else ''
        ub = f' ub={self.unboxed_sig:#x}' if self.unboxed_sig else ''
        return f'{super().attrs()} {"exact" if self.exact else "defaults"}{tag}{ub}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class CallBound(Call):
    """
    Compile-time bound call of a known plain function (from CALL with defaults/kwonly, CALL_KW, CALL_FUNCTION_EX
    with VirtualTuple, or an un-spliced heap-class constructor): `args` is `[func_const, arg_0, ..., arg_{n-1}]`
    already ordered to `localsplus[0..n-1]`, dispatched directly through `CALL_BOUND` (or `ll_call_bound`).
    When `ctor` is True, `args[1]` is the fresh `AllocInstance` returned once `__init__` returns `None`.
    """

    window_size: int
    state_addr: int
    ctor: bool = False
    is_generator: bool = False
    unboxed_sig: int = 0
    ret_ub_sig: int = 0
    ret_shape: UnboxedRetShape | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    SCRATCH = 26
    MEETS = True

    @property
    def window(self) -> int:
        return self.window_size

    def attrs(self) -> str:
        ub = f' ub={self.unboxed_sig:#x}' if self.unboxed_sig else ''
        gen = ' gen' if self.is_generator else ''
        return f'{len(self.args) - 1} @{self.instr.offset}' + (' ctor' if self.ctor else '') + gen + ub


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ExtractOut(Op):
    """
    Read output slot `index` from the caller-allocated `out_buf` populated by a committed `UNBOXED_RET_MULTI`
    `CallKnown`/`CallBound` (`args[0]`). Produces an unboxed `INT`/`FLOAT`/`BOOL` or an owned `Rep.REF` stackref.
    """

    index: int
    rep: Rep | None = Rep.REF

    def attrs(self) -> str:
        return f'[{self.index}]'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class CallEx(Call):
    """
    CALL_FUNCTION_EX: `func(*args)` or `func(*args, **kwargs)`.
    When `virtual` is True, `args` is `[func, arg_0, ..., arg_{n-1}]` unpacked from a VirtualTuple with no keywords
    (zero tuple/dict allocation), calling `rt_call_vec`. When `bound` is True, `args` is
    `[func, self, callargs, kwargs_or_null]` from a `VirtualBoundMethod`, passed in borrowed scratch to
    `rt_call_ex` without allocating a `PyMethodObject`. Otherwise `args` is the 4-slot window calling
    `rt_call_ex`.
    """

    virtual: bool = False
    bound: bool = False

    SCRATCH = 11

    @property
    def window(self) -> int:
        return 4

    def attrs(self) -> str:
        if self.virtual:
            return f'@{self.instr.offset} virtual {len(self.args) - 1}'
        return f'@{self.instr.offset}' + (' bound' if self.bound else '')


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class CallMapCtor(Op):
    """
    Fused `ctor(map(fn, seq))`: `args` is `[ctor, fn, seq]`, `owned` records which of those 3 stack entries were
    owned by the consumed 6-slot window (`[ctor, Null, map, Null, fn, seq]`). Dispatches directly to
    `rt_call_map_ctor`, bypassing `map` / iterator allocation and `partial_vectorcall` / `paal_eval_frame`.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    owned: tuple[bool, bool, bool]
    window_size: int = 6
    observed: bool = False
    rep: Rep | None = Rep.REF

    ARG_REPS = (Rep.REF, Rep.REF, Rep.REF)
    SCRATCH = 3

    @property
    def window(self) -> int:
        return self.window_size

    def attrs(self) -> str:
        return f'@{self.instr.offset}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ResolveMethod(Op):
    """
    Pure C dynamic method lookup for fused `getattr(args[0], args[1])(...)`: resolves an exact `str` attribute name
    on `Py_TYPE(args[0])` without shadowing or descriptors, returning an owned `PyFunctionObject` (zero `PyMethodObject`
    allocation) or leaving through `state` on any miss.
    """

    rep: Rep | None = Rep.REF
    type: type | None = types.FunctionType

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True


class CTarget(ta.NamedTuple):
    """A C function called directly: its address, its PyMethodDef's flags, and the `self` it is called with."""

    meth: int
    flags: int
    self_addr: int | None  # None: the receiver below the callable (a method descriptor's)
    cls_addr: int = 0      # non-zero for METH_METHOD | METH_FASTCALL | METH_KEYWORDS (defining class)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class CallC(Call):
    """
    CALL of a C callable, the C function called directly (CPython's CALL_BUILTIN_* and CALL_METHOD_DESCRIPTOR_*,
    paal.sites.calls.CCall): a builtin function or bound builtin method with nothing below it, or - `method` - a
    method descriptor with its receiver below it, of the descriptor's own type. The arguments are lent: the window
    stays the frame's across the call and is the caller's to give up after it (`Release`) - also where the guards
    refuse (another callable, a calling convention that is not one of the four) and the call is made through the
    callable's vectorcall, which lends them likewise.

    `target`: the callable is a constant - a builtin function, or a method descriptor whose receiver's type the
    graph has guarded - so the function, its convention and its self are known here and nothing is asked.
    """

    method: bool
    target: CTarget | None = None
    pure: bool = False
    mutates: bool = False
    ll_helper: str | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    arg_guards: tuple[tuple[int, tuple[type, ...]], ...] = ()
    bound_descr: object | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    bound_ml: int = 0
    landing: Landing | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    MEETS = True
    SCRATCH = 10  # the argument vector (8), then the function's PyMethodDef and its self where they are read

    def attrs(self) -> str:
        return (
            f'{super().attrs()} {"method" if self.method else "builtin"}' +
            (' known' if self.target else '') +
            (' pure' if self.pure else '') +
            (f' {self.ll_helper}' if self.ll_helper else '') +
            (f' or land in {self.landing.entry.name}' if self.landing is not None else '')
        )


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class CallLruCache(Call):
    """
    Fast cache-hit lookup for a 1-arg unbounded `@functools.cache` (`maxsize=None`, `typed=False`) wrapper:
    inlines `lru_cache_hit_inline` specialized on `key_cls` (`str` / `int`) with zero tuple allocation and zero
    Python callbacks; leaves cleanly through `state` on cache miss or non-str/int argument.
    """

    wrapper: object = dc.field() | dc.field_options(repr_fn='short')
    key_cls: type | None = None

    def attrs(self) -> str:
        kt = self.key_cls.__name__ if self.key_cls is not None else '?'
        return f'{super().attrs()} lru_cache ({kt})'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class CallBuiltin(Call):
    """
    CALL of a builtin whose work is one step in C (paal.sites.calls.BuiltinCall, by `kind`): `len(x)`, `bool(x)`,
    `weakref.ref(x)`, a weakref called, `object.__init__` reached through `super()`. Guarded by the callable's
    identity (`func_addr`; for a weakref called, its exact type) unless the graph knows it (`sure`); a miss is the
    callable's vectorcall. The window as for `CallC`: lent, and the caller's to give up.
    """

    kind: str
    func_addr: int
    sure: bool = False
    landing: Landing | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    MEETS = True
    SCRATCH = 1  # a length, on its way to being an int

    def attrs(self) -> str:
        return (
            f'{self.kind} {super().attrs()}' +
            (f' or land in {self.landing.entry.name}' if self.landing is not None else '')
        )


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class CallRecord(Call):
    """
    CALL of a record's class with exactly its fields (paal.sites.records): the instance made in place - allocated
    as the class allocates, each field a new reference - where the callable is that very class at the planned
    version and what makes its instances is still what it was. A NamedTuple (docs/86): its generated `__new__`,
    which the runtime's ll_new_tuple_record checks through the site's `cell`. A dataclass, or any class whose
    `__init__` only stores its fields (docs/87; `ctor.kind`): each store as planned, by ll_new_dataclass.
    Anything else is the callable's vectorcall. The window as for `CallC`: lent, and the caller's to give up.
    """

    ctor: RecordCtor = dc.field() | dc.field_options(repr_fn='short')
    cell: int
    pure: bool = False
    # Deferred PEA materialization after `emit_record_guards` already verified class/init/cell at the original site:
    # allocates via `ll_alloc_dataclass_unchecked` with OOM-only error handling (never leaves through `state`).
    unchecked: bool = False

    MEETS = True
    SCRATCH = 8

    def attrs(self) -> str:
        return (
            f'{"record" if self.ctor.kind == "tuple" else self.ctor.kind} {super().attrs()}' +
            (' pure' if self.pure else '') +
            (' unchecked' if self.unchecked else '')
        )


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BackEdge(Op):
    """
    JUMP_BACKWARD's look at the eval breaker on the way round a loop (ceval's _CHECK_PERIODIC), mostly in line: the
    breaker is still the word this code was entered at, and a count of the trips round has not run out - or the
    runtime's periodic work is done (a quiescent state reported, what is pending run), with the frame in order as
    `state` has it. What that raises is raised at `instr`; and where it says the frame's code is now watched, or
    where the Python it ran took a frame object while locals were pending, the frame is the interpreter's, at
    `instr`.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    deopt_on_pending: bool = False

    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class CheckBreaker(Op):
    """
    After a call, as the interpreter ends its CALL: the thread's eval breaker is still what it was when this code
    was entered. Where it is not: pending work - a signal's handler, the collector - is run, with the frame in order
    as `state` has it, what it raises raised at the CALL `instr`; and where the breaker says the frame's code is now
    instrumented (a debugger arrived during the call) the code leaves through `state`, to the instruction after.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')

    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IsInstanceKnown(Op):
    """
    `isinstance(args[0], args[1])` where the answer is to be had without running anything: the object's type is
    the very class; or the runtime knows it (ll_isinstance_remembered - a base of the type's, a plain class the
    type is no kind of, an ABC's remembered answer). Where it does not, the instruction leaves through `state`,
    and the call is whoever takes over's to make. For the body of a call spliced in, where nothing may run.
    `cached`: as IsInstance's.
    """

    cached: bool = False
    abc_cached: bool = False
    exact_types: tuple[type, ...] = ()
    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True
    MEETS_W = True

    def attrs(self) -> str:
        if self.abc_cached:
            return 'abc-cached'
        return 'cached' if self.cached else ''


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IsSubclassKnown(Op):
    """
    `issubclass(args[0], args[1])` where the answer is available in pure C without running Python (plain `type`
    subtype check or remembered ABC answer), leaving through `state` otherwise. For spliced bodies.
    """

    rep: Rep | None = Rep.BOOL

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True
    MEETS = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class WeakrefGet(Op):
    """
    A weak reference called - args[0], known to be exactly a `weakref.ref` - for what it refers to: a new reference
    to that, or to None where it is gone (PyWeakref_GetRef). Nothing runs and nothing is raised.
    """

    rep: Rep | None = Rep.REF

    ARG_REPS = (Rep.REF,)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class WeakrefNew(Op):
    """
    `weakref.ref(args[0])` (1-arg, no callback): pure C `PyWeakref_NewRef(args[0], NULL)` running no Python on
    the fast path; raises `TypeError` on the cold error path if `args[0]` does not support weak references.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    rep: Rep | None = Rep.REF
    type: type | None = None

    ARG_REPS = (Rep.REF,)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardEmptyDict(Op):
    """
    args[0] is exactly a dict, and empty; else the code leaves through `state`. What `**kwargs` is where a call
    passes it on and no keyword was given - then nothing need be made of it (docs/86).
    """

    LEAVES = True
    ARG_REPS = (Rep.REF,)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardNoFrameObject(Op):
    """
    Python has run since the frame was last this code's alone. Nothing can have written a local of the frame without a
    frame object to write it through (`f_locals`), so if there is one now the code leaves through `state` and the
    interpreter reads the locals where they are; if there is none, what this code knows of them stands.
    """


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Resumed(Op):
    """
    The result of a call whose body was spliced in, on the way where the body could not go on and the interpreter
    finished the callee from the frame it never had (states.CalleeFrame, docs/79): a reference of the code's own.
    The first instruction of the block such a way arrives at. `depth`: where on the operand stack the result goes -
    `observed`: it is left in the frame as well.
    """

    depth: int
    observed: bool = False
    rep: Rep | None = Rep.REF


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GetIter(Op):
    """
    Pure C `PyObject_GetIter` of `args[0]`, guarded to be an exact built-in iterable (`list`, `tuple`, `range`,
    `dict`, `str`, `bytes`, `bytearray`, `set`, `frozenset`, `collections.deque`): never runs Python.
    """

    kind: type
    rep: Rep | None = Rep.REF
    ARG_REPS = (Rep.REF,)

    def attrs(self) -> str:
        return class_name(self.kind)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class IterItem(Op):
    """Next item produced by an in-body ForIter, loaded from the lowering's iter-item slot: an owned reference."""

    rep: Rep | None = Rep.REF
    ARG_REPS = ()


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BuildTuple(Op):
    """
    Pure BUILD_TUPLE of up to 8 REF operands: steals owned operands and borrows non-owned ones via scratch without
    touching the frame or running Python. Works both at top level and inside spliced bodies.
    """

    owned: tuple[bool, ...] = ()
    rep: Rep | None = Rep.REF
    type: type | None = tuple

    SCRATCH = 8

    def attrs(self) -> str:
        return str(len(self.args))


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BuildList(Op):
    """
    Pure BUILD_LIST of up to 8 REF operands: steals owned operands and borrows non-owned ones via scratch without
    touching the frame or running Python. Works both at top level and inside spliced bodies.
    """

    owned: tuple[bool, ...] = ()
    rep: Rep | None = Rep.REF
    type: type | None = list

    SCRATCH = 8

    def attrs(self) -> str:
        return str(len(self.args))


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class MakeGen1(Op):
    """
    Direct in-place creation of a 1-arg (`self`) generator for a guarded `__iter__` generator function (e.g.
    `GET_YIELD_FROM_ITER` / `GET_ITER` on a class whose `__iter__` is a plain generator). Pure C; leaves through
    `state` if the generator code is not ready or monitored.
    """

    func: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')
    state_addr: int = 0
    rep: Rep | None = Rep.REF
    type: type | None = types.GeneratorType

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        name = getattr(self.func, '__qualname__', '?')
        return f'{name}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class MakeFunction(Op):
    """
    MAKE_FUNCTION (`args = [code_const]`): allocates `PyFunction_New(code, frame->f_funcobj->func_globals)`
    directly without syncing the frame or forcing `MaterializeLocal` / `GuardNoFrameObject`. Runs no Python.
    """

    rep: Rep | None = Rep.REF
    type: type | None = types.FunctionType

    ARG_REPS = (Rep.REF,)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class SetFuncAttr(Op):
    """SET_FUNCTION_ATTRIBUTE (args=[func, attr]): installs `attr` into `func` by `oparg`, stealing `attr` if owned."""

    oparg: int = 0
    owned: bool = False

    ARG_REPS = (Rep.REF, Rep.REF)

    def attrs(self) -> str:
        return str(self.oparg)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ListAppend(Op):
    """Pure LIST_APPEND into an exact list (args[0]), stealing args[1] when `owned` is True; runs no Python."""

    owned: bool = False

    ARG_REPS = (Rep.REF, Rep.REF)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ListExtend(Op):
    """
    Pure LIST_EXTEND / `list.extend` of an exact list (args[0]) with an exact list or tuple (args[1]). Runs no
    Python; leaves through `state` without modifying the list if args[1] is neither an exact list nor an exact tuple.
    """

    ARG_REPS = (Rep.REF, Rep.REF)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StoreListInt(Op):
    """
    `args[0][args[1]] = args[2]` for an exact `list` (guarded before it), a machine int `args[1]` (negative counts
    from the end), and an object `args[2]` (stolen when `owned` is True). Optional `args[3]` (`ArrayBuf('list')`)
    and `args[4]` (`ArrayLen`) provide a locked/unique loop- or block-hoisted `ob_item` buffer and length. Returns
    the overwritten element as a new owned reference so the caller releases it outside the lock without syncing the
    frame on the fast path; leaves through `state` without modifying the list on contended lock or out-of-bounds
    index. Runs no Python.
    """

    owned: bool = False
    rep: Rep | None = Rep.REF

    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class StoreDictItem(Op):
    """
    `args[0][args[1]] = args[2]` for an exact `dict` (guarded before it), a pure built-in key `args[1]`, and an
    object `args[2]` (stolen when `owned` is True). Writes lock-free on thread-owned unwatched combined dicts and
    returns the overwritten value (or `NULL` on insert) for out-of-lock release; leaves through `state` without
    modifying the dict on watched/split/non-pure/uncertain/contended/OOM cases. Runs no Python.
    """

    owned: bool = False
    key_type: type | None = None
    rep: Rep | None = Rep.REF

    LEAVES = True
    SCRATCH = 1


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardTupleLen(Op):
    """args[0] (guarded to be an exact tuple) has exactly `size` items; else leave through `state`."""

    size: int

    ARG_REPS = (Rep.REF,)
    LEAVES = True

    def attrs(self) -> str:
        return str(self.size)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class TupleItem(Op):
    """A new reference to item `index` of args[0], an exact tuple whose length has been guarded. Never leaves."""

    index: int
    borrowed: bool = False
    rep: Rep | None = Rep.REF

    ARG_REPS = (Rep.REF,)

    def attrs(self) -> str:
        return f'[{self.index}] borrowed' if self.borrowed else f'[{self.index}]'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class UnpackList(Op):
    """
    Unpack exact list args[0] of length `size` (<= 8) under its object lock into the lowering's scratch buffer
    (reverse order: scratch[0] is item[size - 1], scratch[size - 1] is item[0]). Leaves through `state` on size
    mismatch or lock contention; runs no Python.
    """

    size: int

    ARG_REPS = (Rep.REF,)
    LEAVES = True
    SCRATCH = 8

    def attrs(self) -> str:
        return str(self.size)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class UnpackItem(Op):
    """Owned stackref loaded from the lowering's scratch slot `index` immediately after `UnpackList`."""

    index: int
    rep: Rep | None = Rep.REF

    ARG_REPS = ()

    def attrs(self) -> str:
        return f'[{self.index}]'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class CopyFreeVars(Op):
    """COPY_FREE_VARS in line: copy `count` closure cells from `frame->f_funcobj` into `localsplus[base:]`."""

    count: int
    base: int

    ARG_REPS = ()

    def attrs(self) -> str:
        return f'{self.count} @{self.base}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BuildEmptyDict(Op):
    """Allocate a fresh empty `dict` via `PyDict_New()`. Runs no Python."""

    rep: Rep | None = Rep.REF
    type: type | None = dict

    ARG_REPS = ()


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BuildDict(Op):
    """
    Pure BUILD_MAP of 1..8 pure-key `(k, v)` pairs (`args = [k0, v0, ..., k_{n-1}, v_{n-1}]`): allocates a fresh
    `dict` via `ll_build_map` and closes any `owned[i]` inputs without running Python.
    """

    owned: tuple[bool, ...] = ()
    rep: Rep | None = Rep.REF
    type: type | None = dict

    SCRATCH = 16

    def attrs(self) -> str:
        return str(len(self.args) // 2)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class BuildEmptySet(Op):
    """Allocate a fresh empty `set` via `ll_build_set(NULL, 0)` (`PySet_New(NULL)`). Runs no Python."""

    rep: Rep | None = Rep.REF
    type: type | None = set

    ARG_REPS = ()


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class AllocInstance(Op):
    """
    Allocate a fresh uninitialized instance of heap class `cls` via `tp->tp_alloc(tp, 0)`.
    Returns an owned reference; on OOM (NULL), unwinds with the raised Python exception at `instr`.
    """

    cls: type
    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    version: int = 0
    rep: Rep | None = Rep.REF

    ARG_REPS = ()

    def attrs(self) -> str:
        return self.cls.__name__


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualTuple(Op):
    """
    Compile-time virtual `*args` tuple inside a spliced body: emits zero hot-path instructions; folded by `Truth`,
    `Length`, `Item`, `UnpackSequence`, and `CALL_FUNCTION_EX`, and materialized on demand only on cold leave/push
    paths (or if the tuple escapes).
    """

    rep: Rep | None = Rep.REF
    type: type | None = tuple

    SCRATCH = 8

    def attrs(self) -> str:
        return str(len(self.args))


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualEmptyDict(Op):
    """
    Compile-time virtual empty `**kwargs` dict inside a spliced body: emits zero hot-path instructions; folded by
    `Truth`, `Length`, and `GuardEmptyDict`, and materialized via `PyDict_New()` only on cold leave/push paths (or
    if the dict escapes).
    """

    rep: Rep | None = Rep.REF
    type: type | None = dict

    ARG_REPS = ()


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualFunc(Op):
    """
    Compile-time virtual local function / genexpr (`args = [code_const, cell_0, ..., cell_{k-1}]`): emits zero
    hot-path instructions; consumed directly by local closure splicing or `<genexpr>` fusion without allocating a
    `PyFunctionObject` or closure tuple, and materialized via `PyFunction_New` (+ `PyFunction_SetClosure`) only on
    escape or cold leave/push paths.
    """

    rep: Rep | None = Rep.REF
    type: type | None = types.FunctionType

    SCRATCH = 8

    def attrs(self) -> str:
        co = self.args[0].obj if self.args and isinstance(self.args[0], Const) else None
        nm = getattr(co, 'co_name', '?')
        nc = max(0, len(self.args) - 1)
        return f'{nm}({nc})' if nc else str(nm)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualBoundMethod(Op):
    """
    Compile-time virtual bound method from fused `getattr(obj, name)` (`args = [func, obj]`): emits zero hot-path
    instructions; consumed directly by `Call` or `CallEx(virtual=True)` without allocating a `PyMethodObject`, and
    materialized via `PyMethod_New(func, obj)` only on cold leave/push paths.
    """

    obj_owned: bool = False
    rep: Rep | None = Rep.REF
    type: type | None = types.MethodType

    ARG_REPS = (Rep.REF, Rep.REF)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualRecord(Op):
    """
    Escape-analyzed non-escaping `CallRecord(kind='dataclass', pure=True)` or `AllocInstance`
    (`args = [cls_const, f0, ..., f_{n-1}]`): emits zero hot-path instructions; field/member loads fold directly
    to the scalar/ref values, and the real instance is materialized (via `ll_alloc_dataclass_unchecked` when
    `ctor is not None`, or `tp_alloc` + `alloc_stores` when `ctor is None`) only on cold leave/push paths.
    """

    ctor: RecordCtor | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    alloc_stores: tuple[tuple[int, str, str], ...] = ()
    owned_mask: int = 0
    nullable: bool = False  # If True, `args = [cls_const, is_none_bool, f0, ...]` -> cold path returns None if is_none
    rep: Rep | None = Rep.REF

    SCRATCH = 8

    def attrs(self) -> str:
        nm = class_name(self.type) if self.type is not None else 'record'
        return f'{nm}?' if self.nullable else nm


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualList(Op):
    """
    Escape-analyzed non-escaping mutable `list` (`args = [e0, ..., e_{n-1}]`, or `[is_none_bool, e0, ...]` when
    `nullable=True`): emits zero hot-path instructions and materializes via `PyList_New(0)` / `ll_make_list_steal`
    only on cold leave/push paths.
    """

    nullable: bool = False
    rep: Rep | None = Rep.REF
    type: type | None = list

    SCRATCH = 16

    def attrs(self) -> str:
        n = len(self.args) - (1 if self.nullable else 0)
        return f'{n}?' if self.nullable else str(n)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualDict(Op):
    """
    Escape-analyzed non-escaping mutable `dict` (`args = [k0, v0, ..., k_{n-1}, v_{n-1}]` in exact insertion order,
    or `[is_none_bool, k0, v0, ...]` when `nullable=True`): emits zero hot-path instructions and materializes via
    `PyDict_New()` / `ll_build_map` only on cold leave/push paths.
    """

    nullable: bool = False
    rep: Rep | None = Rep.REF
    type: type | None = dict

    SCRATCH = 16

    def attrs(self) -> str:
        n = (len(self.args) - (1 if self.nullable else 0)) // 2
        return f'{n}?' if self.nullable else str(n)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualSeqIter(Op):
    """
    Escape-analyzed non-escaping top-level sequence iterator (`tuple`, `list`, or polymorphic `list | tuple` when
    `kind is None`, forward or `reversed()` when `reverse=True`): steals an owned reference to `args[0]` (`seq`) and
    keeps its index in a promotable local alloca (zero iterator object allocation). Frame slots hold `seq` for GC
    visibility/unwinding and materialize a real iterator only on cold deopt (`DEOPT_SENTINEL`) paths.
    """

    kind: type | None = None
    reverse: bool = False
    sliced: bool = False
    none_mask: int = 0
    unboxed_int: bool = False
    unboxed_float: bool = False
    rep: Rep | None = Rep.REF

    def attrs(self) -> str:
        k = class_name(self.kind) if self.kind is not None else 'list|tuple'
        if self.sliced:
            base = f'slice {k}'
        elif self.reverse:
            base = f'rev {k}'
        else:
            base = k
        if self.unboxed_int:
            return f'{base} int'
        if self.unboxed_float:
            return f'{base} float'
        return base


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualTupleIter(Op):
    """
    Escape-analyzed non-escaping top-level iterator over a non-escaping `BuildTuple(a0..a_{k-1})` (`1 <= k <= 4`,
    forward or `reverse=True`): owns strong references to each element `args[0..k-1]` directly in SSA and keeps
    its index in a promotable local alloca (zero `PyTupleObject` and zero `PyTupleIterObject` allocation).
    """

    reverse: bool = False
    rep: Rep | None = Rep.REF

    def attrs(self) -> str:
        return f'rev {len(self.args)}' if self.reverse else str(len(self.args))


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualRangeIter(Op):
    """
    Escape-analyzed non-escaping top-level `range(start, stop, step)` iterator: keeps `(cur, rem[, step])` in
    promotable register allocas (zero `range` / `range_iterator` allocation, zero per-step refcounting or boxing).
    Leaves through `state` only when dynamic `step == 0`. Materializes a real `range_iterator` only on cold deopt.
    """

    rep: Rep | None = Rep.REF

    ARG_REPS = (Rep.INT, Rep.INT, Rep.INT)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class RangeIdx(Op):
    """Unboxed machine int produced by a `VirtualRangeIter` / `VirtualSeqIter` `ForIter`, loaded from range-idx slot."""

    rep: Rep | None = Rep.INT
    ARG_REPS = ()


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class FloatIterVal(Op):
    """Unboxed `f64` produced by a `VirtualSeqIter` `ForIter` over a `RawFloatList`, loaded from float-iter slot."""

    rep: Rep | None = Rep.FLOAT
    ARG_REPS = ()


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class GuardListOrTuple(Op):
    """args[0] is an exact `list` or exact `tuple`; else leave through `state`. Runs no Python."""

    ARG_REPS = (Rep.REF,)
    LEAVES = True


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualEnumIter(Op):
    """
    Escape-analyzed non-escaping top-level `enumerate(seq)` over an exact `list` or `tuple` (`kind`: `list`, `tuple`,
    or `None` for polymorphic `list | tuple`): steals an owned reference to `args[0]` (`seq`), keeps its index in a
    promotable register alloca, and exposes the 0-based index via `EnumIdx` without allocating `enumerate`, a sequence
    iterator, or per-iteration `(i, elem)` 2-tuples. Materializes `enumerate(seq_iter, idx)` only on cold deopt.
    """

    kind: type | None = None
    rep: Rep | None = Rep.REF

    ARG_REPS = (Rep.REF,)

    def attrs(self) -> str:
        return class_name(self.kind) if self.kind is not None else 'list|tuple'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class EnumIdx(Op):
    """Unboxed 0-based index produced by a `VirtualEnumIter` `ForIter`, loaded from the enum-idx slot."""

    rep: Rep | None = Rep.INT
    ARG_REPS = ()


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualZipIter(Op):
    """
    Escape-analyzed non-escaping top-level 2..4-argument `zip(seq0, ..., strict=...)` over `list`, `tuple`,
    polymorphic `list | tuple` (`None`), `bytes`, `str`, `range`, `array.array`, `VirtualTuple`, or
    `BuildIntList`: owns strong references to non-virtual REF `args[0..k-1]`, keeps its shared index in a
    promotable register alloca, yields slot `j` via `LoadStack` (`j == 0`, boxed) or `ZipVal(index=j)` (and
    unboxed `Rep.INT`/`Rep.FLOAT` when `unboxed_reps[j]` is set), and materializes `zip(it0, ..., strict=...)`
    only on cold deopt (including length mismatch when `strict=True`).
    """

    kinds: tuple[type | None, ...] = ()
    strict: bool = False
    unboxed_reps: tuple[Rep | None, ...] = ()
    rep: Rep | None = Rep.REF

    def attrs(self) -> str:
        ks = ' '.join(class_name(k) if k is not None else 'list|tuple' for k in self.kinds)
        parts: list[str] = [ks]
        if self.strict:
            parts.append('strict')
        if self.unboxed_reps:
            ur = ','.join(r.value if r is not None else 'ref' for r in self.unboxed_reps)
            parts.append(f'unboxed=({ur})')
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ZipVal(Op):
    """Element (`0 <= index <= 3`) produced by a `VirtualZipIter` `ForIter` (owned REF or unboxed INT/FLOAT)."""

    index: int = 1
    rep: Rep | None = Rep.REF
    ARG_REPS = ()

    def attrs(self) -> str:
        parts: list[str] = []
        if self.index != 1:
            parts.append(f'[{self.index}]')
        if self.rep is not Rep.REF and self.rep is not None:
            parts.append(self.rep.value)
        return ' '.join(parts)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualDictIter(Op):
    """
    Escape-analyzed non-escaping top-level `for k in d`, `for k in d.keys()`, `for v in d.values()`, or
    `for k, v in d.items()` (`mode`: 0=keys, 1=values, 2=unpacked items) on `dict` or `frozendict` (`frozen=True`):
    steals an owned reference to `args[0]`, walks `PyDictKeys` entries in line without allocating a view, iterator, or
    `(k, v)` 2-tuple, and materializes a real `dict_*iterator` only on cold deopt (including mutation or cross-thread
    sharing for mutable `dict`).
    """

    mode: int = 0
    frozen: bool = False
    rep: Rep | None = Rep.REF

    ARG_REPS = (Rep.REF,)

    def attrs(self) -> str:
        m = ('keys', 'values', 'items')[self.mode]
        return f'frozen {m}' if self.frozen else m


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class DictIterVal(Op):
    """Owned value reference produced by a `VirtualDictIter(mode=2)` `ForIter`, loaded from the dict-val slot."""

    rep: Rep | None = Rep.REF
    ARG_REPS = ()


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class VirtualSetIter(Op):
    """
    Escape-analyzed non-escaping top-level `for x in s:` over an exact `set` (`frozen=False`) or `frozenset`
    (`frozen=True`): steals an owned reference to `args[0]`, keeps `(pos, start_used, rem)` in promotable register
    allocas, and walks `PySetObject.table` directly without allocating a `set_iterator`. Materializes `iter(s)` at
    `(pos, start_used, rem)` only on cold deopt.
    """

    frozen: bool = False
    rep: Rep | None = Rep.REF

    ARG_REPS = (Rep.REF,)

    def attrs(self) -> str:
        return 'frozenset' if self.frozen else 'set'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class AbcToken(Op):
    """Inline load of `_abcmodule_state.abc_invalidation_counter` as an unboxed `Rep.INT` (leaves if >= 2**30)."""

    addr: int
    rep: Rep | None = Rep.INT

    ARG_REPS = ()
    LEAVES = True


# a bytecode instruction that is one call


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Leaf(Op):
    """
    `instr`, by its recipe (paal.opinfo): the helper the interpreter's instruction comes down to, called on the
    objects `args` are - the recipe's inputs `names`, lent to it - with the frame in order, since most can run
    Python (an `__eq__`, an `__iter__`) and all can raise: an error goes where the instruction's errors go. Its
    value is what the recipe leaves that was not there before, if anything: a reference of the code's own, or a
    flag where the recipe makes a bool of an int (`x in y`, a truth test). `pops`: how many of the frame's stack
    entries it takes. `gives_up`: of `args`, those whose reference the stack owned - by index, with the entry's
    depth - which the instruction gives up itself once the helper has returned, as the interpreter's does: the
    frame is in order then, each one's slot emptied first, so a finalizer finds the frame as it should.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    names: tuple[str, ...]
    pops: int
    gives_up: tuple[tuple[int, int], ...] = ()
    observed: bool = False  # what it leaves is left in the frame as well (the lifter's)

    def attrs(self) -> str:
        return f'{self.instr.opinfo.name} {self.instr.oparg} @{self.instr.offset}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Compare(Op):
    """
    COMPARE_OP on two general objects (`args[0]`, `args[1]`): PyObject_RichCompare, and where `as_bool` is set
    (oparg & 16) its result made a bool (PyObject_IsTrue). Works both at top level and inside spliced bodies.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    op: int
    as_bool: bool = False
    gives_up: tuple[bool, bool] = (False, False)
    observed: bool = False
    # 0 or 1 when that operand is an immutable identity-eq Const (type/None/function/module/object): inline fast path.
    identity_side: int = -1

    ARG_REPS = (Rep.REF, Rep.REF)
    MEETS_W = True

    def attrs(self) -> str:
        return (
            f'{self.op}' + (' bool' if self.as_bool else '') +
            (' id' if self.identity_side >= 0 else '') + f' @{self.instr.offset}'
        )


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class MakeContainer(Op):
    """
    BUILD_TUPLE / BUILD_LIST / BUILD_SET / BUILD_MAP / BUILD_STRING / BUILD_SLICE: builds a container from the top
    `len(args)` entries on the frame's stack via `shim`. Works both at top level and inside spliced bodies.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    shim: str
    gives_up: tuple[bool, ...] = ()
    observed: bool = False
    rep: Rep | None = Rep.REF

    def attrs(self) -> str:
        return f'{self.instr.opinfo.name} {self.instr.oparg} @{self.instr.offset}'


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class PopExcept(Op):
    """
    POP_EXCEPT: restore `tstate->exc_info->exc_value` from `args[0]` (`None` -> `NULL`), closing the previous
    value. Fast-paths `exc_info->exc_value == NULL and args[0] is None` inline without touching the frame or
    boxing pending unboxed locals.
    """

    next_offset: int
    rep: Rep | None = None

    ARG_REPS = (Rep.REF,)
    LEAVES = False


# a bytecode instruction, as it is


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Generic(Op):
    """
    `instr` itself, run on the frame once the frame is as `state` has it - `args` are the stack entries it takes, for
    the record: the frame is where it finds them. A branch instruction's value is its flag.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    frameless_ok: bool = True

    def attrs(self) -> str:
        return f'{self.instr.opinfo.name} {self.instr.oparg} @{self.instr.offset}'


LANDING_OPS: tuple[type[Op], ...] = (
    LoadField,
    DeleteField,
    DictItem,
    Item,
    BytesItem,
    ByteArrayItem,
    CallBuiltin,
    CallC,
)


def op_landing(op: Op) -> Landing | None:
    """Return `op.landing` for any HIR op that supports zero-overhead exception landings, else `None`."""

    if isinstance(op, (LoadField, DeleteField, DictItem, Item, BytesItem, ByteArrayItem, CallBuiltin, CallC)):
        return op.landing
    return None


def is_raw_int_list_val(v: Value) -> bool:
    """True if `v` is a `BuildIntList` or a `Phi` that can receive one."""

    if isinstance(v, BuildIntList):
        return True
    if not isinstance(v, Phi):
        return False
    seen: set[int] = set()
    work: list[Value] = [v]
    while work:
        cur = work.pop()
        if isinstance(cur, BuildIntList):
            return True
        if isinstance(cur, Phi) and id(cur) not in seen:
            seen.add(id(cur))
            work.extend(cur.incoming)
    return False


def is_raw_float_list_val(v: Value) -> bool:
    """True if `v` is a float `BuildIntList` (`is_float=True`) or a `Phi` that can receive one."""

    if isinstance(v, BuildIntList):
        return v.is_float
    if not isinstance(v, Phi):
        return False
    seen: set[int] = set()
    work: list[Value] = [v]
    while work:
        cur = work.pop()
        if isinstance(cur, BuildIntList):
            if cur.is_float:
                return True
        elif isinstance(cur, Phi) and id(cur) not in seen:
            seen.add(id(cur))
            work.extend(cur.incoming)
    return False


def viter_owned_ref_args(op: VirtualTupleIter | VirtualZipIter) -> list[Value]:
    """Return every owned `Rep.REF` value held by `VirtualTupleIter`/`VirtualZipIter` (expanding `VirtualTuple`)."""

    out: list[Value] = []
    for a in op.args:
        if is_raw_int_list_val(a):
            continue
        if isinstance(a, VirtualTuple):
            for e in a.args:
                if e.rep is Rep.REF and not isinstance(e, (Const, Null, BoxBool)):
                    out.append(e)
        else:
            out.append(a)
    return out
