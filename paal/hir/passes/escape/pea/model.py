"""
Core data model for CFG-wide Partial Escape Analysis (`pea`).

Designed around an extensible `ObjectDesc` hierarchy:
- `AllocDesc`: heap instances from `AllocInstance` (slotted classes, `no_gc` structs, `PyMemberDef`, `SoaView`).
- `RecordDesc`: dataclass instances from pure `CallRecord` (both frozen and mutable).
- `TupleDesc`: fixed-length tuples from `BuildTuple`.
- `ListDesc`: bounded mutable lists from `BuildList`.
- `DictDesc`: bounded constant-pure-key mutable dicts from `BuildEmptyDict` / `BuildDict`.
"""
import typing as ta

from ..... import _rt
from .....bytecode.decoding import DecodedInstr
from .....sites.caches import RecordCtor
from .....utils import dataclasses as dc
from ....ir.graphs import Block
from ....ir.ops import AllocInstance
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import BuildDict
from ....ir.ops import BuildEmptyDict
from ....ir.ops import BuildList
from ....ir.ops import BuildTuple
from ....ir.ops import CallBound
from ....ir.ops import CallKnown
from ....ir.ops import CallRecord
from ....ir.ops import Const
from ....ir.ops import ConstInt
from ....ir.ops import Op
from ....ir.reps import Rep
from ....ir.values import Value
from ..common import is_nofin_cls


##


VId: ta.TypeAlias = int

# Field key formats:
# - AllocDesc object slot:  ('f', offset)
# - AllocDesc primitive:    ('m', offset, kind)
# - RecordDesc field:       ('r', field_idx)
# - TupleDesc element:      ('t', elem_idx)
# - ListDesc element:       ('l', elem_idx)
# - DictDesc entry:         ('d', canon_key)  # slot.meta holds the original first-inserted `Const` key `Value`
FieldKey: ta.TypeAlias = tuple[ta.Any, ...]

MAX_VIRTUAL_LIST_LEN: int = 16
MAX_VIRTUAL_DICT_ITEMS: int = 8


def canon_dict_key(v: Value) -> tuple[str, ta.Any] | None:
    """
    Canonical hashable key for a constant pure built-in dict key, preserving exact Python equality semantics
    (`1 == True`, `0 == False`, distinct from `'1'` / `b'1'` / `None`). Returns `None` for non-const or float/custom
    keys so dynamic or cross-numeric-type keys always escape soundly.
    """

    if not isinstance(v, Const):
        return None
    obj = v.obj
    t = type(obj)
    if t is str:
        return ('str', obj)
    if t is bytes:
        return ('bytes', obj)
    if obj is None:
        return ('none', None)
    if t is int or t is bool:
        return ('int', int(obj))
    return None


@dc.dataclass(slots=True)
class FieldSlot:
    """
    Abstract contents of one field/element inside a virtual object.

    `val`: SSA value holding the field contents (possibly unboxed `INT`/`FLOAT`/`BOOL` unwrapped from a `Box*`).
    `vid`: if non-None, this field holds a nested reference to virtual object `vid`.
    `owned`: True if the virtual object owns a reference to `val` (for `Rep.REF` non-const, non-virtual values).
    `needs_dup`: True if commit must emit `Dup(val)` (unless stolen from an immediately-following `Close`) when
        capturing this slot's value.
    `stolen_from_alloc`: True if ownership was already transferred from the original allocation op (e.g. `BuildTuple`
        with `owned[i]=True`).
    `boxed_from`: original `BoxInt`/`BoxFloat`/`BoxBool` op that was unwrapped to produce scalar `val`, if any.
    `meta`: descriptor-specific metadata (e.g. `(attr, slot_flag)` for `AllocDesc` fields or `attr` for members).
    """

    val: Value = dc.field() | dc.field_options(repr_fn='short')
    vid: VId | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    owned: bool = False
    needs_dup: bool = False
    stolen_from_alloc: bool = False
    boxed_from: Op | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    meta: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')

    def clone(self) -> FieldSlot:
        return FieldSlot(
            val=self.val,
            vid=self.vid,
            owned=self.owned,
            needs_dup=self.needs_dup,
            stolen_from_alloc=self.stolen_from_alloc,
            boxed_from=self.boxed_from,
            meta=self.meta,
        )


@dc.dataclass(frozen=True, slots=True)
class ObjectDesc:
    """Abstract descriptor for one virtualizable allocation kind."""

    cls: type
    alloc_op: Op = dc.field() | dc.field_options(repr_fn='short')
    alloc_block: Block = dc.field() | dc.field_options(repr_fn='short')

    @property
    def version(self) -> int:
        return 0

    @property
    def fixed_keys(self) -> tuple[FieldKey, ...] | None:
        return None

    def merge_key(self) -> tuple[ta.Any, ...]:
        raise NotImplementedError


@dc.dataclass(frozen=True, slots=True)
class AllocDesc(ObjectDesc):
    """Descriptor for `AllocInstance(cls, version)` (no `__del__`, no `__weakref__`)."""

    type_version: int
    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')

    @property
    def version(self) -> int:
        return self.type_version

    def merge_key(self) -> tuple[ta.Any, ...]:
        return ('alloc', self.cls, self.type_version)


@dc.dataclass(frozen=True, slots=True)
class RecordDesc(ObjectDesc):
    """Descriptor for pure `CallRecord(ctor=RecordCtor(kind='dataclass'))`."""

    ctor: RecordCtor = dc.field() | dc.field_options(repr_fn='short')
    cls_val: Value = dc.field() | dc.field_options(repr_fn='short')
    null_val: Value = dc.field() | dc.field_options(repr_fn='short')
    init_fn: ta.Any = dc.field() | dc.field_options(repr_fn='short')
    init_ver: int
    cell_obj: ta.Any = dc.field() | dc.field_options(repr_fn='short')
    cell_want: ta.Any = dc.field() | dc.field_options(repr_fn='short')
    offset_to_idx: ta.Mapping[int, int] = dc.field() | dc.field_options(repr_fn='short')
    nfields: int
    from_call: bool = False
    out_placeholders: tuple[Value, ...] = dc.field(default=()) | dc.field_options(repr_fn='short')

    @property
    def version(self) -> int:
        return self.ctor.version

    @property
    def fixed_keys(self) -> tuple[FieldKey, ...]:
        return tuple(('r', k) for k in range(self.nfields))

    def merge_key(self) -> tuple[ta.Any, ...]:
        return ('record', self.cls, self.ctor.version, self.nfields)


@dc.dataclass(frozen=True, slots=True)
class TupleDesc(ObjectDesc):
    """Descriptor for `BuildTuple` (or `UNBOXED_RET_MULTI` tuple call) of fixed arity `size`."""

    size: int
    from_call: bool = False
    out_placeholders: tuple[Value, ...] = dc.field(default=()) | dc.field_options(repr_fn='short')

    @property
    def fixed_keys(self) -> tuple[FieldKey, ...]:
        return tuple(('t', k) for k in range(self.size))

    def merge_key(self) -> tuple[ta.Any, ...]:
        return ('tuple', self.size)


@dc.dataclass(frozen=True, slots=True)
class ListDesc(ObjectDesc):
    """Descriptor for bounded mutable `list` from `BuildList` (tracks length `0..MAX_VIRTUAL_LIST_LEN`)."""

    init_size: int

    def merge_key(self) -> tuple[ta.Any, ...]:
        return ('list',)


@dc.dataclass(frozen=True, slots=True)
class DictDesc(ObjectDesc):
    """Descriptor for bounded mutable `dict` from `BuildEmptyDict` / `BuildDict` (pure constant keys)."""

    init_size: int

    def merge_key(self) -> tuple[ta.Any, ...]:
        return ('dict',)


def make_desc(blk: Block, op: Op) -> ObjectDesc | None:
    """Return an `ObjectDesc` if `op` is a virtualizable allocation site, else `None`."""

    if isinstance(op, AllocInstance):
        if not is_nofin_cls(op.cls):
            return None
        return AllocDesc(
            cls=op.cls,
            alloc_op=op,
            alloc_block=blk,
            type_version=op.version,
            instr=op.instr,
        )

    if isinstance(op, CallRecord) and op.pure and not op.unchecked:
        ctor = op.ctor

        if (
            ctor.kind != 'dataclass' or
            ctor.meta_addr != 0 or
            ctor.init_fn is None or
            not (1 <= ctor.nfields <= 8) or
            len(ctor.field_map) != ctor.nfields or
            len(op.args) != 2 + ctor.nfields or
            op.state is None or
            not isinstance(op.args[0], Const) or
            not isinstance(op.args[0].obj, type) or
            id(op.args[0].obj) != ctor.type_addr or
            not isinstance(op.args[1], Value)
        ):
            return None

        cls = op.args[0].obj
        if not is_nofin_cls(cls):
            return None

        init_fn = ctor.init_fn
        init_ver = _rt.code_version(init_fn.__code__)
        if not init_ver:
            return None

        cell_obj: ta.Any = None
        cell_want: ta.Any = None
        if ctor.cell_addr:
            cell_raw = ctor.cell_addr & ~1
            cell_want = object.__setattr__ if (ctor.cell_addr & 1) else object

            for c in (init_fn.__closure__ or ()):
                if id(c) == cell_raw:
                    cell_obj = c
                    break

            if cell_obj is None:
                return None

            try:
                if cell_obj.cell_contents is not cell_want:
                    return None
            except ValueError:
                return None

        offset_to_idx = dict(ctor.field_map)
        if len(offset_to_idx) != ctor.nfields:
            return None

        return RecordDesc(
            cls=cls,
            alloc_op=op,
            alloc_block=blk,
            ctor=ctor,
            cls_val=op.args[0],
            null_val=op.args[1],
            init_fn=init_fn,
            init_ver=init_ver,
            cell_obj=cell_obj,
            cell_want=cell_want,
            offset_to_idx=offset_to_idx,
            nfields=ctor.nfields,
        )

    if isinstance(op, BuildTuple):
        if len(op.args) > 16:
            return None

        return TupleDesc(
            cls=tuple,
            alloc_op=op,
            alloc_block=blk,
            size=len(op.args),
        )

    if isinstance(op, BuildList):
        # Leave `BuildList` with `state is not None` (`(*t[:i], x, ...)` unpacking) for `TupleSplice` fusion.
        if op.state is not None or len(op.args) > 8:
            return None
        return ListDesc(
            cls=list,
            alloc_op=op,
            alloc_block=blk,
            init_size=len(op.args),
        )

    if isinstance(op, BuildEmptyDict):
        return DictDesc(
            cls=dict,
            alloc_op=op,
            alloc_block=blk,
            init_size=0,
        )

    if isinstance(op, BuildDict):
        if not (2 <= len(op.args) <= 2 * MAX_VIRTUAL_DICT_ITEMS) or len(op.args) % 2 != 0:
            return None
        n_pairs = len(op.args) // 2
        if any(canon_dict_key(op.args[2 * i]) is None for i in range(n_pairs)):
            return None
        return DictDesc(
            cls=dict,
            alloc_op=op,
            alloc_block=blk,
            init_size=n_pairs,
        )

    if isinstance(op, (CallKnown, CallBound)) and op.ret_ub_sig and op.ret_shape is not None and not op.unboxed_sig:
        shape = op.ret_shape
        if shape.kind == 'tuple':
            return TupleDesc(
                cls=tuple,
                alloc_op=op,
                alloc_block=blk,
                size=len(shape.out_rep_codes),
                from_call=True,
            )

        if shape.kind == 'record':
            s_cls = shape.cls
            s_ctor = shape.ctor
            if (
                s_cls is None or
                s_ctor is None or
                s_ctor.kind != 'dataclass' or
                s_ctor.meta_addr != 0 or
                s_ctor.init_fn is None or
                len(s_ctor.field_map) != s_ctor.nfields or
                len(shape.out_rep_codes) != s_ctor.nfields or
                not is_nofin_cls(s_cls)
            ):
                return None

            init_fn = s_ctor.init_fn
            init_ver = shape.init_ver
            if not init_ver:
                return None

            cell_obj_c: ta.Any = None
            cell_want_c: ta.Any = None
            if s_ctor.cell_addr:
                cell_raw = s_ctor.cell_addr & ~1
                cell_want_c = object.__setattr__ if (s_ctor.cell_addr & 1) else object
                for c in (init_fn.__closure__ or ()):
                    if id(c) == cell_raw:
                        cell_obj_c = c
                        break
                if cell_obj_c is None:
                    return None
                try:
                    if cell_obj_c.cell_contents is not cell_want_c:
                        return None
                except ValueError:
                    return None

            offset_to_idx_c = dict(s_ctor.field_map)
            if len(offset_to_idx_c) != s_ctor.nfields:
                return None

            return RecordDesc(
                cls=s_cls,
                alloc_op=op,
                alloc_block=blk,
                ctor=s_ctor,
                cls_val=op.args[0],
                null_val=op.args[0],
                init_fn=init_fn,
                init_ver=init_ver,
                cell_obj=cell_obj_c,
                cell_want=cell_want_c,
                offset_to_idx=offset_to_idx_c,
                nfields=s_ctor.nfields,
                from_call=True,
            )

        return None

    return None


def make_field_slot(
        arg: Value,
        aliases: ta.Mapping[Value, VId],
        *,
        stolen_from_alloc: bool = False,
        meta: ta.Any = None,
) -> FieldSlot:
    """Construct a `FieldSlot` for a value stored into a virtual object, unwrapping scalar boxes."""

    if arg in aliases:
        return FieldSlot(
            val=arg,
            vid=aliases[arg],
            owned=False,
            stolen_from_alloc=stolen_from_alloc,
            meta=meta,
        )

    if isinstance(arg, (BoxInt, BoxFloat, BoxBool)):
        return FieldSlot(
            val=arg.args[0],
            owned=False,
            stolen_from_alloc=stolen_from_alloc,
            boxed_from=arg,
            meta=meta,
        )

    if arg.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL) or isinstance(arg, (Const, ConstInt)):
        return FieldSlot(val=arg, owned=False, meta=meta)

    if stolen_from_alloc:
        return FieldSlot(val=arg, owned=True, stolen_from_alloc=True, meta=meta)

    return FieldSlot(val=arg, owned=True, needs_dup=True, meta=meta)


@dc.dataclass(slots=True)
class ObjState:
    """
    Lattice state of one tracked object `vid` at a program point:
    - `kind == 'virtual'`: not materialized yet; `fields` holds current SSA contents.
    - `kind == 'half_virtual'`: materialized on some incoming CFG paths (`mat_val` on those edges), still virtual on
      others; `fields` holds merged SSA contents so read-only uses after the merge need ZERO hot-path materialization!
    - `kind == 'escaped'`: materialized on all paths reaching this point (`mat_val` is the heap SSA value); `fields`
      remains non-None if no clobbering op has mutated the escaped object's fields since materialization.
    """

    vid: VId
    desc: ObjectDesc = dc.field() | dc.field_options(repr_fn='short')
    kind: ta.Literal['virtual', 'half_virtual', 'escaped']
    fields: dict[FieldKey, FieldSlot] | None = dc.field() | dc.field_options(repr_fn='short')
    mat_val: Value | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    # For `half_virtual`: blocks/edges where `vid` is still virtual vs already materialized
    # (used if a later op writes or escapes a `half_virtual` object).
    merge_block: Block | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    edge_states: dict[
        Block,
        tuple[
            ta.Literal['virtual', 'escaped'],
            Value | None,
            dict[FieldKey, FieldSlot] | None,
        ],
    ] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    # For `AllocDesc`: whether we are still inside a clean, rewindable pre-init/ctor-init window, plus the
    # `VId`s that already existed when this `AllocInstance` ran (mutating any of them invalidates rewind).
    init_rewind_clean: bool = False
    pre_init_vids: frozenset[VId] = dc.field(default_factory=frozenset) | dc.field_options(repr_fn='short')
    # True if this object has been externally mutated or cannot be read virtually.
    clobbered: bool = False
    # Live owned SSA aliases of this virtual object (e.g. `alloc_op`, deleted `Dup`s, owned `SwapLocal`/reads).
    # Tracks exact refcount token multiplicity so materialization never under-counts live references.
    live_refs: set[Value] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')

    def clone(self) -> ObjState:
        return ObjState(
            vid=self.vid,
            desc=self.desc,
            kind=self.kind,
            fields={k: s.clone() for k, s in self.fields.items()} if self.fields is not None else None,
            mat_val=self.mat_val,
            merge_block=self.merge_block,
            edge_states=dict(self.edge_states) if self.edge_states is not None else None,
            init_rewind_clean=self.init_rewind_clean,
            pre_init_vids=self.pre_init_vids,
            clobbered=self.clobbered,
            live_refs=set(self.live_refs),
        )


@dc.dataclass(frozen=True, slots=True)
class NullableEntry:
    """
    Tagged union `None | Virtual(vid)` created at a CFG merge of `Const(None)` and `Virtual(vid)`.
    `is_none` is a `Rep.BOOL` SSA value (`True` when `None`, `False` when `Virtual(vid)`).
    """

    is_none: Value = dc.field() | dc.field_options(repr_fn='short')
    vid: VId
    none_val: Value = dc.field() | dc.field_options(repr_fn='short')
    merge_block: Block = dc.field() | dc.field_options(repr_fn='short')


@dc.dataclass(slots=True)
class LocalBinding:
    """Abstract binding of frame local `index`."""

    vid: VId | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    nullable: NullableEntry | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    live_flag: Value | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    store_op: Op | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    def clone(self) -> LocalBinding:
        return LocalBinding(
            vid=self.vid,
            nullable=self.nullable,
            live_flag=self.live_flag,
            store_op=self.store_op,
        )


@dc.dataclass(slots=True)
@dc.class_options(default_repr_fn='short')
class VirtualState:
    """Per-program-point abstract state for the forward RPO analysis."""

    objects: dict[VId, ObjState] = dc.field(default_factory=dict)
    aliases: dict[Value, VId] = dc.field(default_factory=dict)
    nullables: dict[Value, NullableEntry] = dc.field(default_factory=dict)
    locals_: dict[int, LocalBinding] = dc.field(default_factory=dict)
    # Locals whose real frame slot may currently hold a live non-virtual Python object.
    slot_has_real: set[int] = dc.field(default_factory=set)
    # Scalar values unwrapped from `LoadField` of an unboxed virtual field (for direct `Unbox*` folding):
    # maps `LoadField`/`TupleItem` -> `(raw_scalar, owning_vid)`.
    unboxed_loads: dict[Value, tuple[Value, VId]] = dc.field(default_factory=dict)
    # Known constant/unboxed values produced by folded ops (e.g. `IsNone` -> `is_none` bool):
    # maps `orig_op` -> `(folded_val, owning_vid)`.
    folded_vals: dict[Value, tuple[Value, VId]] = dc.field(default_factory=dict)
    # Underlying field value for folded REF reads (for no-finalizer provenance tracking without rewriting uses).
    read_origin: dict[Value, Value] = dc.field(default_factory=dict)
    # Folded `SwapLocal` / `StoreField(keeps=True)` / `StoreListInt` / `StoreDictItem` ops whose old value was
    # NULL/virtual (strip Close/Release without ever aliasing the live object or triggering `release_dtors`!).
    null_markers: dict[Value, VId] = dc.field(default_factory=dict)
    # Pending slots from a folded `UnpackList` awaiting its immediately following `UnpackItem [k]` ops in the same
    # block: `(vid, [slot_{n-1}, ..., slot_0])` matching `UnpackList`'s reverse scratch order.
    pending_unpack: tuple[VId, list[FieldSlot]] | None = None

    def clone(self) -> VirtualState:
        return VirtualState(
            objects={vid: st.clone() for vid, st in self.objects.items()},
            aliases=dict(self.aliases),
            nullables=dict(self.nullables),
            locals_={idx: lb.clone() for idx, lb in self.locals_.items()},
            slot_has_real=set(self.slot_has_real),
            unboxed_loads=dict(self.unboxed_loads),
            folded_vals=dict(self.folded_vals),
            read_origin=dict(self.read_origin),
            null_markers=dict(self.null_markers),
            pending_unpack=None,
        )

    def resolve_vid(self, v: Value) -> VId | None:
        return self.aliases.get(v)

    def is_virtual(self, v: Value) -> bool:
        vid = self.aliases.get(v)
        if vid is None:
            return False
        ost = self.objects.get(vid)
        return ost is not None and ost.kind == 'virtual'

    def is_readable_virtual(self, v: Value) -> bool:
        vid = self.aliases.get(v)
        if vid is None:
            return False
        ost = self.objects.get(vid)
        return ost is not None and ost.kind in ('virtual', 'half_virtual') and ost.fields is not None
