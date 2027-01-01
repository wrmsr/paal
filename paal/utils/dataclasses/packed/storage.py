"""
Packed AoS storage class generator (`build_storage_class_op`) and post-install finalizer (`finalize_packed_storage`).

Each method group is emitted by a focused helper using `PyWriter`, preserving HIR splicing, PEA view virtualization,
`ByteArrayNew` / `ByteArrayExtendZero`, and loop-hoisted `ArrayBuf('ba')` shapes.
"""
from ...pygen import PyWriter
from ..generation.globals import INDEX_ERROR_GLOBAL
from ..generation.globals import INT_GLOBAL
from ..generation.globals import OBJECT_NEW_GLOBAL
from ..generation.globals import OBJECT_SETATTR_GLOBAL
from ..generation.globals import SLICE_GLOBAL
from ..generation.globals import TYPE_ERROR_GLOBAL
from ..generation.globals import TYPE_GLOBAL
from ..generation.globals import VALUE_ERROR_GLOBAL
from ..generation.globals import register_fn_global
from ..generation.ops import AddClassOp
from ..generation.ops import Ref
from ..generation.ops import add_ref
from ..names import OWNER_CLS_IDENT
from ..names import PACKED_CLS_ATTR
from ..names import PACKED_META_ATTR
from ..names import PACKED_STORAGE_ATTR
from ..names import PACKED_VIEW_ATTR
from ..processing.base import ProcessingContext
from .base import PACKED_BASE_GLOBAL
from .base import PACKED_PACK_INTO_GLOBAL
from .base import PACKED_UNPACK_GLOBALS
from .planning import PackedPlan


##


def finalize_packed_storage(
        ret_cls: type,
        storage_cls: type,
        ctx: ProcessingContext,
        view_cls: type,
) -> None:
    """Attach owning dataclass, finalized view class, and packed layout metadata to `storage_cls`."""

    plan = ctx[PackedPlan]
    setattr(storage_cls, PACKED_CLS_ATTR, ret_cls)
    setattr(storage_cls, PACKED_VIEW_ATTR, view_cls)
    setattr(storage_cls, PACKED_META_ATTR, plan.meta if plan is not None else (0, (), ()))


FINALIZE_PACKED_STORAGE_GLOBAL = register_fn_global('finalize_packed_storage', finalize_packed_storage)


##


def _view_ctor_expr(plan: PackedPlan, idx_expr: str) -> str:
    if plan.has_scalars:
        return f'{PACKED_VIEW_ATTR}(self, {idx_expr} * {plan.stride})'
    return f'{PACKED_VIEW_ATTR}(self, {idx_expr})'


def _emit_pack_owner(
        w: PyWriter,
        plan: PackedPlan,
        off_expr: str,
        item_expr: str,
        refs: set[Ref],
) -> None:
    if not plan.chunks:
        return
    pack_id = add_ref(PACKED_PACK_INTO_GLOBAL, refs).ident
    for ch in plan.chunks:
        coff = f'{off_expr} + {ch.base_offset}' if ch.base_offset else off_expr
        args = ', '.join(f'{item_expr}.{sf.slot_name}' for sf in ch.fields)
        w.line(f'{pack_id}({ch.fmt!r}, self._buf, {coff}, {args})')


def _emit_init_grow_len(w: PyWriter, plan: PackedPlan, refs: set[Ref]) -> None:
    stride = plan.stride
    with w.def_('_init_storage', ('self', 'cap=4')):
        if stride > 0:
            w.line(f'self._buf = bytearray(cap * {stride})')
            w.line('self._n = 0')
            w.line('self._cap = cap')
        else:
            w.line('self._n = 0')
        for oc in plan.obj_cols:
            w.line(f'self.{oc.col_attr} = []')

    if stride > 0:
        w.blank()
        with w.def_('_grow', ('self',)):
            w.line('cap = self._cap')
            w.line('grow = cap if cap > 0 else 4')
            w.line(f'self._buf.extend(bytes(grow * {stride}))')
            w.line('self._cap = cap + grow')

        w.blank()
        with w.def_('_ensure_cap', ('self', 'need')):
            w.line('cap = self._cap')
            with w.block('if need <= cap:'):
                w.line('return')
            w.line('new_cap = cap if cap > 0 else 4')
            with w.block('while new_cap < need:'):
                w.line('new_cap *= 2')
            w.line(f'self._buf.extend(bytes((new_cap - cap) * {stride}))')
            w.line('self._cap = new_cap')

    # __len__ & __bool__ (1-op functions so HIR always splices them cleanly)
    w.blank()
    with w.def_('__len__', ('self',)):
        w.line('return self._n')

    w.blank()
    with w.def_('__bool__', ('self',)):
        w.line('return self._n != 0')


def _emit_getitem(w: PyWriter, plan: PackedPlan, refs: set[Ref]) -> None:
    type_id = add_ref(TYPE_GLOBAL, refs).ident
    int_id = add_ref(INT_GLOBAL, refs).ident
    slice_id = add_ref(SLICE_GLOBAL, refs).ident
    obj_new_id = add_ref(OBJECT_NEW_GLOBAL, refs).ident
    idx_err_id = add_ref(INDEX_ERROR_GLOBAL, refs).ident
    type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
    stride = plan.stride

    # Fast int path including negative wrap inline so HIR always splices with a single unmerged view return.
    w.blank()
    with w.def_('__getitem__', ('self', 'idx')):
        with w.block(f'if {type_id}(idx) is {int_id}:'):
            w.line('n = self._n')
            with w.block('if idx < 0:'):
                w.line('idx += n')
            with w.block('if idx >= 0:'):
                with w.block('if idx < n:'):
                    w.line(f'return {_view_ctor_expr(plan, "idx")}')
            w.line(f'raise {idx_err_id}("Packed index out of range")')
        w.line('return self._getitem_slow(idx)')

    w.blank()
    with w.def_('_getitem_slow', ('self', 'idx')):
        with w.block(f'if {type_id}(idx) is {slice_id}:'):
            w.line('start, stop, step = idx.indices(self._n)')
            w.line('m = len(range(start, stop, step))')
            w.line(f'out = {obj_new_id}(self.__class__)')
            if stride > 0:
                with w.block('if step == 1:'):
                    w.line(f'out._buf = self._buf[start * {stride}:stop * {stride}]')
                with w.block('else:'):
                    w.line(f'buf = bytearray(m * {stride})')
                    w.line('sbuf = self._buf')
                    w.line('k = 0')
                    with w.block('for si in range(start, stop, step):'):
                        w.line(f'so = si * {stride}')
                        w.line(f'do = k * {stride}')
                        w.line(f'buf[do:do + {stride}] = sbuf[so:so + {stride}]')
                        w.line('k += 1')
                    w.line('out._buf = buf')
                w.line('out._cap = m')
            w.line('out._n = m')
            for oc in plan.obj_cols:
                w.line(f'out.{oc.col_attr} = self.{oc.col_attr}[idx]')
            w.line('return out')
        with w.block(f'if isinstance(idx, {int_id}):'):
            w.line('return self[int(idx)]')
        w.line(f'raise {type_err_id}(f"Packed indices must be integers or slices, not {{{type_id}(idx).__name__}}")')


def _emit_setitem_and_delitem(w: PyWriter, plan: PackedPlan, refs: set[Ref]) -> None:
    type_id = add_ref(TYPE_GLOBAL, refs).ident
    int_id = add_ref(INT_GLOBAL, refs).ident
    slice_id = add_ref(SLICE_GLOBAL, refs).ident
    obj_new_id = add_ref(OBJECT_NEW_GLOBAL, refs).ident
    idx_err_id = add_ref(INDEX_ERROR_GLOBAL, refs).ident
    type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
    val_err_id = add_ref(VALUE_ERROR_GLOBAL, refs).ident
    stride = plan.stride

    # Fast non-negative int + real cls path; negative/view/slice/errors outlined to _setitem_slow.
    w.blank()
    with w.def_('__setitem__', ('self', 'idx', 'value')):
        if not plan.has_scalars and not plan.has_objs:
            with w.block(f'if {type_id}(idx) is {int_id} and 0 <= idx < self._n:'):
                w.line(f'vcls = {type_id}(value)')
                with w.block(f'if vcls is {OWNER_CLS_IDENT} or vcls is {PACKED_VIEW_ATTR}:'):
                    w.line('return')
            w.line('self._setitem_slow(idx, value)')
        else:
            with w.block(f'if {type_id}(idx) is {int_id} and {type_id}(value) is {OWNER_CLS_IDENT}:'):
                with w.block('if 0 <= idx < self._n:'):
                    if stride > 0:
                        w.line(f'off = idx * {stride}')
                        _emit_pack_owner(w, plan, 'off', 'value', refs)
                    for oc in plan.obj_cols:
                        w.line(f'self.{oc.col_attr}[idx] = value.{oc.slot_name}')
                    w.line('return')
            w.line('self._setitem_slow(idx, value)')

    w.blank()
    with w.def_('_setitem_slow', ('self', 'idx', 'value')):
        with w.block(f'if {type_id}(idx) is not {int_id}:'):
            w.line('self._set_slice(idx, value)')
            w.line('return')
        w.line('n = self._n')
        with w.block('if idx < 0:'):
            w.line('idx += n')
        with w.block('if idx < 0 or idx >= n:'):
            w.line(f'raise {idx_err_id}("Packed assignment index out of range")')
        w.line(f'vcls = {type_id}(value)')
        with w.block(f'if vcls is {OWNER_CLS_IDENT}:'):
            if stride > 0:
                w.line(f'off = idx * {stride}')
                _emit_pack_owner(w, plan, 'off', 'value', refs)
            for oc in plan.obj_cols:
                w.line(f'self.{oc.col_attr}[idx] = value.{oc.slot_name}')
            if not plan.has_scalars and not plan.has_objs:
                w.line('return')
        with w.block(f'elif vcls is {PACKED_VIEW_ATTR}:'):
            if stride > 0:
                w.line(f'off = idx * {stride}')
                w.line('vo = value._off')
                w.line(f'self._buf[off:off + {stride}] = value._vec._buf[vo:vo + {stride}]')
            if plan.has_objs:
                w.line('src = value._vec')
                w.line(f'si = value._off // {stride}' if stride > 0 else 'si = value._idx')
                for oc in plan.obj_cols:
                    w.line(f'self.{oc.col_attr}[idx] = src.{oc.col_attr}[si]')
            if not plan.has_scalars and not plan.has_objs:
                w.line('return')
        with w.block('else:'):
            w.line(
                f'raise {type_err_id}('
                f'f"expected {{{OWNER_CLS_IDENT}.__qualname__}}, got {{vcls.__qualname__}}")',
            )

    w.blank()
    with w.def_('_set_slice', ('self', 'idx', 'value')):
        with w.block(f'if isinstance(idx, {int_id}):'):
            w.line('self[int(idx)] = value')
            w.line('return')
        with w.block(f'if {type_id}(idx) is not {slice_id}:'):
            w.line(
                f'raise {type_err_id}('
                f'f"Packed indices must be integers or slices, not {{{type_id}(idx).__name__}}")',
            )
        with w.block('if value.__class__ is not self.__class__:'):
            w.line(f'tmp = {obj_new_id}(self.__class__)')
            w.line('tmp._init_storage(4)')
            w.line('tmp.extend(value)')
            w.line('value = tmp')
        with w.block('elif value is self:'):
            w.line('value = self.copy()')
        if stride > 0:
            w.line('start, stop, step = idx.indices(self._n)')
            with w.block('if step == 1:'):
                w.line('vlen = value._n')
                w.line(f'del self._buf[self._n * {stride}:]')
                w.line(f'self._buf[start * {stride}:stop * {stride}] = value._buf[:vlen * {stride}]')
                w.line('self._n = self._n - max(0, stop - start) + vlen')
                w.line(f'self._cap = len(self._buf) // {stride}')
                for oc in plan.obj_cols:
                    w.line(f'self.{oc.col_attr}[idx] = value.{oc.col_attr}')
            with w.block('else:'):
                w.line('indices = range(start, stop, step)')
                w.line('vlen = value._n')
                with w.block('if len(indices) != vlen:'):
                    w.line(
                        f'raise {val_err_id}('
                        f'f"attempt to assign sequence of size {{vlen}} to extended slice of size {{len(indices)}}")',
                    )
                w.line('vbuf = value._buf')
                w.line('k = 0')
                with w.block('for di in indices:'):
                    w.line(f'do = di * {stride}')
                    w.line(f'so = k * {stride}')
                    w.line(f'self._buf[do:do + {stride}] = vbuf[so:so + {stride}]')
                    w.line('k += 1')
                for oc in plan.obj_cols:
                    w.line(f'self.{oc.col_attr}[idx] = value.{oc.col_attr}')
        elif plan.has_objs:
            for oc in plan.obj_cols:
                w.line(f'self.{oc.col_attr}[idx] = value.{oc.col_attr}')
            w.line(f'self._n = len(self.{plan.obj_cols[0].col_attr})')
        else:
            w.line('dummy = [None] * self._n')
            w.line('dummy[idx] = [None] * value._n')
            w.line('self._n = len(dummy)')

    w.blank()
    with w.def_('__delitem__', ('self', 'idx')):
        with w.block(f'if {type_id}(idx) is {int_id}:'):
            w.line('n = self._n')
            with w.block('if idx < 0:'):
                w.line('idx += n')
            with w.block('if idx < 0 or idx >= n:'):
                w.line(f'raise {idx_err_id}("Packed assignment index out of range")')
            if stride > 0:
                with w.block('if idx < n - 1:'):
                    w.line(f'off = idx * {stride}')
                    w.line(f'del self._buf[off:off + {stride}]')
                    w.line('self._cap -= 1')
            for oc in plan.obj_cols:
                w.line(f'del self.{oc.col_attr}[idx]')
            w.line('self._n = n - 1')
        with w.block(f'elif {type_id}(idx) is {slice_id}:'):
            if stride > 0:
                w.line('start, stop, step = idx.indices(self._n)')
                with w.block('if step == 1:'):
                    w.line('cnt = max(0, stop - start)')
                    with w.block('if cnt > 0:'):
                        w.line(f'del self._buf[start * {stride}:stop * {stride}]')
                        w.line('self._n -= cnt')
                        w.line(f'self._cap = len(self._buf) // {stride}')
                with w.block('else:'):
                    w.line('to_del = sorted(range(start, stop, step), reverse=True)')
                    with w.block('for di in to_del:'):
                        w.line(f'do = di * {stride}')
                        w.line(f'del self._buf[do:do + {stride}]')
                    w.line('self._n -= len(to_del)')
                    w.line(f'self._cap = len(self._buf) // {stride}')
                for oc in plan.obj_cols:
                    w.line(f'del self.{oc.col_attr}[idx]')
            elif plan.has_objs:
                for oc in plan.obj_cols:
                    w.line(f'del self.{oc.col_attr}[idx]')
                w.line(f'self._n = len(self.{plan.obj_cols[0].col_attr})')
            else:
                w.line('dummy = [None] * self._n')
                w.line('del dummy[idx]')
                w.line('self._n = len(dummy)')
        with w.block('else:'):
            with w.block(f'if isinstance(idx, {int_id}):'):
                w.line('del self[int(idx)]')
                w.line('return')
            w.line(
                f'raise {type_err_id}(f"Packed indices must be integers or slices, not {{{type_id}(idx).__name__}}")',
            )


def _emit_mutations(w: PyWriter, plan: PackedPlan, refs: set[Ref]) -> None:
    type_id = add_ref(TYPE_GLOBAL, refs).ident
    obj_new_id = add_ref(OBJECT_NEW_GLOBAL, refs).ident
    idx_err_id = add_ref(INDEX_ERROR_GLOBAL, refs).ident
    type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
    stride = plan.stride

    # append (view path outlined to _append_slow so both paths stay small and splice cleanly in HIR)
    w.blank()
    if not plan.has_scalars and not plan.has_objs:
        with w.def_('append', ('self', 'item')):
            w.line(f'icls = {type_id}(item)')
            with w.block(f'if icls is not {OWNER_CLS_IDENT} and icls is not {PACKED_VIEW_ATTR}:'):
                w.line(
                    f'raise {type_err_id}('
                    f'f"expected {{{OWNER_CLS_IDENT}.__qualname__}}, got {{icls.__qualname__}}")',
                )
            w.line('self._n += 1')
    else:
        with w.def_('append', ('self', 'item')):
            with w.block(f'if {type_id}(item) is {OWNER_CLS_IDENT}:'):
                w.line('n = self._n')
                if stride > 0:
                    with w.block('if n == self._cap:'):
                        w.line('self._grow()')
                    w.line(f'off = n * {stride}')
                    _emit_pack_owner(w, plan, 'off', 'item', refs)
                for oc in plan.obj_cols:
                    w.line(f'self.{oc.col_attr}.append(item.{oc.slot_name})')
                w.line('self._n = n + 1')
                w.line('return')
            w.line('self._append_slow(item)')

        w.blank()
        with w.def_('_append_slow', ('self', 'item')):
            with w.block(f'if {type_id}(item) is {PACKED_VIEW_ATTR}:'):
                w.line('n = self._n')
                if stride > 0:
                    with w.block('if n == self._cap:'):
                        w.line('self._grow()')
                    w.line(f'off = n * {stride}')
                    w.line('vo = item._off')
                    w.line(f'self._buf[off:off + {stride}] = item._vec._buf[vo:vo + {stride}]')
                if plan.has_objs:
                    w.line('src = item._vec')
                    w.line(f'si = item._off // {stride}' if stride > 0 else 'si = item._idx')
                    for oc in plan.obj_cols:
                        w.line(f'self.{oc.col_attr}.append(src.{oc.col_attr}[si])')
                w.line('self._n = n + 1')
                w.line('return')
            w.line(
                f'raise {type_err_id}('
                f'f"expected {{{OWNER_CLS_IDENT}.__qualname__}}, got {{{type_id}(item).__qualname__}}")',
            )

    # extend
    w.blank()
    with w.def_('extend', ('self', 'items')):
        with w.block('if items.__class__ is self.__class__:'):
            w.line('m = items._n')
            with w.block('if m == 0:'):
                w.line('return')
            if stride > 0:
                w.line('n = self._n')
                w.line(f'src_bytes = bytes(items._buf[:m * {stride}]) if items is self else items._buf[:m * {stride}]')
                w.line('self._ensure_cap(n + m)')
                w.line(f'self._buf[n * {stride}:(n + m) * {stride}] = src_bytes')
            for oc in plan.obj_cols:
                w.line(
                    f'self.{oc.col_attr}.extend(self.{oc.col_attr}.copy() if items is self else items.{oc.col_attr})',
                )
            w.line('self._n += m')
            w.line('return')
        with w.block('for item in items:'):
            w.line('self.append(item)')

    # insert
    w.blank()
    with w.def_('insert', ('self', 'idx', 'item')):
        w.line(f'icls = {type_id}(item)')
        with w.block(f'if icls is not {OWNER_CLS_IDENT} and icls is not {PACKED_VIEW_ATTR}:'):
            w.line(
                f'raise {type_err_id}('
                f'f"expected {{{OWNER_CLS_IDENT}.__qualname__}}, got {{icls.__qualname__}}")',
            )
        w.line('n = self._n')
        with w.block('if idx < 0:'):
            w.line('idx += n')
            with w.block('if idx < 0:'):
                w.line('idx = 0')
        with w.block('elif idx > n:'):
            w.line('idx = n')
        if stride > 0:
            with w.block(f'if icls is {PACKED_VIEW_ATTR}:'):
                w.line('vo = item._off')
                w.line(f'raw_view = bytes(item._vec._buf[vo:vo + {stride}])')
                if plan.has_objs:
                    w.line('src = item._vec')
                    w.line(f'si = vo // {stride}')
            with w.block('if n == self._cap:'):
                w.line('self._grow()')
            with w.block('if idx < n:'):
                w.line(f'self._buf[(idx + 1) * {stride}:(n + 1) * {stride}] = self._buf[idx * {stride}:n * {stride}]')
            w.line(f'off = idx * {stride}')
            with w.block(f'if icls is {OWNER_CLS_IDENT}:'):
                _emit_pack_owner(w, plan, 'off', 'item', refs)
            with w.block('else:'):
                w.line(f'self._buf[off:off + {stride}] = raw_view')
        if plan.has_objs:
            with w.block(f'if icls is {OWNER_CLS_IDENT}:'):
                for oc in plan.obj_cols:
                    w.line(f'self.{oc.col_attr}.insert(idx, item.{oc.slot_name})')
            with w.block('else:'):
                if stride == 0:
                    w.line('src = item._vec')
                    w.line('si = item._idx')
                for oc in plan.obj_cols:
                    w.line(f'self.{oc.col_attr}.insert(idx, src.{oc.col_attr}[si])')
        w.line('self._n = n + 1')

    # materialize(idx) -> real owning dataclass instance (direct slot population, skips __post_init__)
    w.blank()
    with w.def_('materialize', ('self', 'idx')):
        w.line('n = self._n')
        with w.block('if idx < 0:'):
            w.line('idx += n')
        with w.block('if idx < 0 or idx >= n:'):
            w.line(f'raise {idx_err_id}("Packed index out of range")')
        if not plan.has_scalars and not plan.has_objs:
            w.line(f'return {obj_new_id}({OWNER_CLS_IDENT})')
        else:
            setattr_id = add_ref(OBJECT_SETATTR_GLOBAL, refs).ident
            w.line(f'obj = {obj_new_id}({OWNER_CLS_IDENT})')
            if stride > 0:
                w.line('buf = self._buf')
                w.line(f'off = idx * {stride}')
                for sf in plan.scalar_fields:
                    unpack_id = add_ref(PACKED_UNPACK_GLOBALS[sf.kind], refs).ident
                    off_e = f'off + {sf.offset}' if sf.offset else 'off'
                    w.line(f'{setattr_id}(obj, {sf.slot_name!r}, {unpack_id}(buf, {off_e})[0])')
            for oc in plan.obj_cols:
                w.line(f'{setattr_id}(obj, {oc.slot_name!r}, self.{oc.col_attr}[idx])')
            w.line('return obj')

    # pop(idx=-1) -> materialized real dataclass instance (never a dangling view)
    w.blank()
    with w.def_('pop', ('self', 'idx=-1')):
        w.line('n = self._n')
        with w.block('if n == 0:'):
            w.line(f'raise {idx_err_id}("pop from empty Packed")')
        with w.block('if idx < 0:'):
            w.line('idx += n')
        with w.block('if idx < 0 or idx >= n:'):
            w.line(f'raise {idx_err_id}("pop index out of range")')
        if not plan.has_scalars and not plan.has_objs:
            w.line('self._n = n - 1')
            w.line(f'return {obj_new_id}({OWNER_CLS_IDENT})')
        else:
            w.line('res = self.materialize(idx)')
            if stride > 0:
                with w.block('if idx < n - 1:'):
                    w.line(f'off = idx * {stride}')
                    w.line(f'del self._buf[off:off + {stride}]')
                    w.line('self._cap -= 1')
            for oc in plan.obj_cols:
                w.line(f'self.{oc.col_attr}.pop(idx)')
            w.line('self._n = n - 1')
            w.line('return res')

    # clear (retains allocated bytearray capacity for reuse)
    w.blank()
    with w.def_('clear', ('self',)):
        w.line('self._n = 0')
        for oc in plan.obj_cols:
            w.line(f'self.{oc.col_attr}.clear()')

    # copy
    w.blank()
    with w.def_('copy', ('self',)):
        w.line(f'out = {obj_new_id}(self.__class__)')
        w.line('n = self._n')
        if stride > 0:
            w.line(f'out._buf = self._buf[:n * {stride}]')
            w.line('out._cap = n')
        w.line('out._n = n')
        for oc in plan.obj_cols:
            w.line(f'out.{oc.col_attr} = self.{oc.col_attr}.copy()')
        w.line('return out')


def _emit_reverse(w: PyWriter, plan: PackedPlan, refs: set[Ref]) -> None:
    type_id = add_ref(TYPE_GLOBAL, refs).ident
    idx_err_id = add_ref(INDEX_ERROR_GLOBAL, refs).ident
    type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
    stride = plan.stride

    w.blank()
    with w.def_('reverse', ('self',)):
        if stride > 0:
            w.line('buf = self._buf')
            w.line('lo = 0')
            w.line('hi = self._n - 1')
            with w.block('while lo < hi:'):
                w.line(f'lo_o = lo * {stride}')
                w.line(f'hi_o = hi * {stride}')
                w.line(f'tmp = bytes(buf[lo_o:lo_o + {stride}])')
                w.line(f'buf[lo_o:lo_o + {stride}] = buf[hi_o:hi_o + {stride}]')
                w.line(f'buf[hi_o:hi_o + {stride}] = tmp')
                w.line('lo += 1')
                w.line('hi -= 1')
        for oc in plan.obj_cols:
            w.line(f'self.{oc.col_attr}.reverse()')

    w.blank()
    with w.def_('replace_reversed', ('self', 'src', 'n')):
        with w.block('if src.__class__ is not self.__class__:'):
            w.line(
                f'raise {type_err_id}('
                f'f"expected Packed({{{OWNER_CLS_IDENT}.__qualname__}}), got {{{type_id}(src).__qualname__}}")',
            )
        with w.block('if n < 0 or n > src._n:'):
            w.line(f'raise {idx_err_id}("Packed slice length out of range")')
        with w.block('if n == 0:'):
            w.line('self.clear()')
            w.line('return')
        with w.block('if self is src:'):
            if plan.has_objs:
                with w.block('if n < self._n:'):
                    for oc in plan.obj_cols:
                        w.line(f'del self.{oc.col_attr}[n:]')
            w.line('self._n = n')
            w.line('self.reverse()')
            w.line('return')
        if stride > 0:
            w.line('self._ensure_cap(n)')
            w.line('dbuf = self._buf')
            w.line('sbuf = src._buf')
            w.line('j = n - 1')
            with w.block('for k in range(n):'):
                w.line(f'do = k * {stride}')
                w.line(f'so = j * {stride}')
                w.line(f'dbuf[do:do + {stride}] = sbuf[so:so + {stride}]')
                w.line('j -= 1')
        for oc in plan.obj_cols:
            w.line(f'self.{oc.col_attr} = src.{oc.col_attr}[n - 1::-1]')
        w.line('self._n = n')


def _emit_sequence_and_pickle(w: PyWriter, plan: PackedPlan, refs: set[Ref]) -> None:
    obj_new_id = add_ref(OBJECT_NEW_GLOBAL, refs).ident
    stride = plan.stride

    w.blank()
    with w.def_('__add__', ('self', 'other')):
        with w.block('if other.__class__ is not self.__class__:'):
            w.line('return NotImplemented')
        w.line(f'out = {obj_new_id}(self.__class__)')
        w.line('n = self._n + other._n')
        if stride > 0:
            w.line(f'buf = self._buf[:self._n * {stride}]')
            w.line(f'buf.extend(other._buf[:other._n * {stride}])')
            w.line('out._buf = buf')
            w.line('out._cap = n')
        w.line('out._n = n')
        for oc in plan.obj_cols:
            w.line(f'out.{oc.col_attr} = self.{oc.col_attr} + other.{oc.col_attr}')
        w.line('return out')

    w.blank()
    with w.def_('__iter__', ('self',)):
        with w.block('for i in range(self._n):'):
            w.line(f'yield {_view_ctor_expr(plan, "i")}')

    w.blank()
    with w.def_('__reversed__', ('self',)):
        with w.block('for i in range(self._n - 1, -1, -1):'):
            w.line(f'yield {_view_ctor_expr(plan, "i")}')

    w.blank()
    with w.def_('__eq__', ('self', 'other')):
        with w.block('if self is other:'):
            w.line('return True')
        with w.block('if other.__class__ is self.__class__:'):
            w.line('n = self._n')
            with w.block('if n != other._n:'):
                w.line('return False')
            if not plan.has_scalars and not plan.has_objs:
                w.line('return True')
            elif any(sf.kind in ('f32', 'f64') for sf in plan.scalar_fields):
                w.line('return all(self[i] == other[i] for i in range(n))')
            else:
                checks: list[str] = []
                if stride > 0:
                    checks.append(f'self._buf[:n * {stride}] == other._buf[:n * {stride}]')
                for oc in plan.obj_cols:
                    checks.append(f'self.{oc.col_attr} == other.{oc.col_attr}')
                if len(checks) == 1:
                    w.line(f'return {checks[0]}')
                else:
                    with w.parens('return (', ')'):
                        for i, expr in enumerate(checks):
                            suffix = ' and' if i < len(checks) - 1 else ''
                            w.line(f'{expr}{suffix}')
        w.line('return NotImplemented')

    w.blank()
    with w.def_('__getstate__', ('self',)):
        if stride > 0:
            parts = ['self._n', f'bytes(self._buf[:self._n * {stride}])']
        else:
            parts = ['self._n']
        parts.extend(f'self.{oc.col_attr}' for oc in plan.obj_cols)
        with w.parens('return (', ')'):
            for p in parts:
                w.line(f'{p},')

    w.blank()
    with w.def_('__setstate__', ('self', 'state')):
        w.line('n = state[0]')
        w.line('self._n = n')
        idx = 1
        if stride > 0:
            w.line('self._buf = bytearray(state[1])')
            w.line('self._cap = n')
            idx = 2
        for oc in plan.obj_cols:
            w.line(f'self.{oc.col_attr} = state[{idx}]')
            idx += 1


def build_storage_class_op(plan: PackedPlan) -> AddClassOp:
    refs: set[Ref] = set()
    base_id = add_ref(PACKED_BASE_GLOBAL, refs).ident

    slots: list[str] = ['_buf', '_n', '_cap'] if plan.has_scalars else ['_n']
    slots.extend(oc.col_attr for oc in plan.obj_cols)

    w = PyWriter()
    with w.class_(PACKED_STORAGE_ATTR, (base_id,)):
        w.line('__final__ = True')
        with w.parens('__slots__ = (', ')'):
            for s in slots:
                w.line(f'{s!r},')
        w.blank()

        _emit_init_grow_len(w, plan, refs)
        _emit_getitem(w, plan, refs)
        _emit_setitem_and_delitem(w, plan, refs)
        _emit_mutations(w, plan, refs)
        _emit_reverse(w, plan, refs)
        _emit_sequence_and_pickle(w, plan, refs)

    return AddClassOp(
        PACKED_STORAGE_ATTR,
        tuple(w.get_lines()),
        frozenset(refs),
        if_present='replace',
        finalize_hook=FINALIZE_PACKED_STORAGE_GLOBAL,
        finalize_extra_args=(PACKED_VIEW_ATTR,),
    )
