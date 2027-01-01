"""
SoA columnar storage class generator (`build_storage_class_op`) and post-install finalizer (`finalize_soa_storage`).

Each method group is emitted by a focused helper using `PyWriter`, preserving exact HIR splicing / escape-analysis
shapes (small fast paths with cold slow-path helpers, prebuilt empty `array.array` prototypes, zero-alloc views).
"""
from ...pygen import PyWriter
from ..generation.globals import INDEX_ERROR_GLOBAL
from ..generation.globals import INT_GLOBAL
from ..generation.globals import OBJECT_NEW_GLOBAL
from ..generation.globals import OBJECT_SETATTR_GLOBAL
from ..generation.globals import SLICE_GLOBAL
from ..generation.globals import TYPE_ERROR_GLOBAL
from ..generation.globals import TYPE_GLOBAL
from ..generation.globals import register_fn_global
from ..generation.ops import AddClassOp
from ..generation.ops import Ref
from ..generation.ops import add_ref
from ..names import OWNER_CLS_IDENT
from ..names import SOA_CLS_ATTR
from ..names import SOA_SLOT_NAMES_ATTR
from ..names import SOA_STORAGE_ATTR
from ..names import SOA_VIEW_ATTR
from ..processing.base import ProcessingContext
from .base import SOA_BASE_GLOBAL
from .base import SOA_EMPTY_ARRAY_GLOBALS
from .planning import SoaCol
from .planning import SoaPlan


##


def finalize_soa_storage(
        ret_cls: type,
        storage_cls: type,
        ctx: ProcessingContext,
        view_cls: type,
) -> None:
    """Attach owning dataclass, finalized view class, and column metadata to `storage_cls`."""

    plan = ctx[SoaPlan]
    setattr(storage_cls, SOA_CLS_ATTR, ret_cls)
    setattr(storage_cls, SOA_VIEW_ATTR, view_cls)
    setattr(storage_cls, SOA_SLOT_NAMES_ATTR, plan.slot_meta if plan is not None else ())


FINALIZE_SOA_STORAGE_GLOBAL = register_fn_global('finalize_soa_storage', finalize_soa_storage)


##


def _len_expr(cols: tuple[SoaCol, ...]) -> str:
    return f'len(self.{cols[0].col_attr})' if cols else 'self._len'


def _emit_init_and_len(w: PyWriter, cols: tuple[SoaCol, ...], refs: set[Ref]) -> None:
    # _init_columns (slice-copy prebuilt empty array prototypes: ~2.3x faster than `array.array(tc)`)
    with w.def_('_init_columns', ('self',)):
        if not cols:
            w.line('self._len = 0')
        else:
            for c in cols:
                if c.typecode is not None:
                    empty_id = add_ref(SOA_EMPTY_ARRAY_GLOBALS[c.typecode], refs).ident
                    w.line(f'self.{c.col_attr} = {empty_id}[:]')
                else:
                    w.line(f'self.{c.col_attr} = []')

    # __len__ & __bool__ (1-op functions so HIR always splices them cleanly)
    w.blank()
    with w.def_('__len__', ('self',)):
        w.line(f'return {_len_expr(cols)}')

    w.blank()
    with w.def_('__bool__', ('self',)):
        w.line(f'return bool(self.{cols[0].col_attr})' if cols else 'return self._len != 0')


def _emit_getitem(w: PyWriter, cols: tuple[SoaCol, ...], refs: set[Ref]) -> None:
    type_id = add_ref(TYPE_GLOBAL, refs).ident
    int_id = add_ref(INT_GLOBAL, refs).ident
    slice_id = add_ref(SLICE_GLOBAL, refs).ident
    obj_new_id = add_ref(OBJECT_NEW_GLOBAL, refs).ident
    idx_err_id = add_ref(INDEX_ERROR_GLOBAL, refs).ident
    type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
    len_e = _len_expr(cols)

    # Fast int path including negative wrap inline so HIR always splices with a single unmerged view return.
    w.blank()
    with w.def_('__getitem__', ('self', 'idx')):
        with w.block(f'if {type_id}(idx) is {int_id}:'):
            w.line(f'n = {len_e}')
            with w.block('if idx < 0:'):
                w.line('idx += n')
            with w.block('if idx >= 0:'):
                with w.block('if idx < n:'):
                    w.line(f'return {SOA_VIEW_ATTR}(self, idx)')
            w.line(f'raise {idx_err_id}("Soa index out of range")')
        w.line('return self._getitem_slow(idx)')

    w.blank()
    with w.def_('_getitem_slow', ('self', 'idx')):
        with w.block(f'if {type_id}(idx) is {slice_id}:'):
            if not cols:
                w.line('start, stop, step = idx.indices(self._len)')
                w.line(f'out = {obj_new_id}(self.__class__)')
                w.line('out._len = len(range(start, stop, step))')
                w.line('return out')
            else:
                w.line(f'out = {obj_new_id}(self.__class__)')
                for c in cols:
                    w.line(f'out.{c.col_attr} = self.{c.col_attr}[idx]')
                w.line('return out')
        with w.block(f'if isinstance(idx, {int_id}):'):
            w.line('return self[int(idx)]')
        w.line(f'raise {type_err_id}(f"Soa indices must be integers or slices, not {{{type_id}(idx).__name__}}")')


def _emit_setitem_and_delitem(w: PyWriter, cols: tuple[SoaCol, ...], refs: set[Ref]) -> None:
    type_id = add_ref(TYPE_GLOBAL, refs).ident
    int_id = add_ref(INT_GLOBAL, refs).ident
    slice_id = add_ref(SLICE_GLOBAL, refs).ident
    obj_new_id = add_ref(OBJECT_NEW_GLOBAL, refs).ident
    idx_err_id = add_ref(INDEX_ERROR_GLOBAL, refs).ident
    type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
    len_e = _len_expr(cols)

    # Fast non-negative int + real cls path; negative/view/slice/errors outlined to _setitem_slow.
    w.blank()
    with w.def_('__setitem__', ('self', 'idx', 'value')):
        if not cols:
            with w.block(f'if {type_id}(idx) is {int_id} and 0 <= idx < self._len:'):
                w.line(f'vcls = {type_id}(value)')
                with w.block(f'if vcls is {OWNER_CLS_IDENT} or vcls is {SOA_VIEW_ATTR}:'):
                    w.line('return')
            w.line('self._setitem_slow(idx, value)')
        else:
            with w.block(f'if {type_id}(idx) is {int_id} and {type_id}(value) is {OWNER_CLS_IDENT}:'):
                with w.block(f'if 0 <= idx < {len_e}:'):
                    for c in cols:
                        w.line(f'self.{c.col_attr}[idx] = {c.encode_expr(f"value.{c.slot_name}")}')
                    w.line('return')
            w.line('self._setitem_slow(idx, value)')

    w.blank()
    with w.def_('_setitem_slow', ('self', 'idx', 'value')):
        if not cols:
            with w.block(f'if {type_id}(idx) is {int_id}:'):
                w.line('n = self._len')
                with w.block('if idx < 0:'):
                    w.line('idx += n')
                with w.block('if idx < 0 or idx >= n:'):
                    w.line(f'raise {idx_err_id}("Soa assignment index out of range")')
                w.line(f'vcls = {type_id}(value)')
                with w.block(f'if vcls is not {OWNER_CLS_IDENT} and vcls is not {SOA_VIEW_ATTR}:'):
                    w.line(
                        f'raise {type_err_id}('
                        f'f"expected {{{OWNER_CLS_IDENT}.__qualname__}}, got {{vcls.__qualname__}}")',
                    )
                w.line('return')
            w.line('self._set_slice(idx, value)')
        else:
            with w.block(f'if {type_id}(idx) is not {int_id}:'):
                w.line('self._set_slice(idx, value)')
                w.line('return')
            w.line(f'n = {len_e}')
            with w.block('if idx < 0:'):
                w.line('idx += n')
            with w.block('if idx < 0 or idx >= n:'):
                w.line(f'raise {idx_err_id}("Soa assignment index out of range")')
            w.line(f'vcls = {type_id}(value)')
            with w.block(f'if vcls is {OWNER_CLS_IDENT}:'):
                for c in cols:
                    w.line(f'self.{c.col_attr}[idx] = {c.encode_expr(f"value.{c.slot_name}")}')
            with w.block(f'elif vcls is {SOA_VIEW_ATTR}:'):
                w.line('src = value._soa')
                w.line('si = value._idx')
                for c in cols:
                    w.line(f'self.{c.col_attr}[idx] = src.{c.col_attr}[si]')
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
            w.line(f'raise {type_err_id}(f"Soa indices must be integers or slices, not {{{type_id}(idx).__name__}}")')
        with w.block('if value.__class__ is not self.__class__:'):
            w.line(f'tmp = {obj_new_id}(self.__class__)')
            w.line('tmp._init_columns()')
            w.line('tmp.extend(value)')
            w.line('value = tmp')
        if not cols:
            w.line('dummy = [None] * self._len')
            w.line('dummy[idx] = [None] * value._len')
            w.line('self._len = len(dummy)')
        else:
            for c in cols:
                w.line(f'self.{c.col_attr}[idx] = value.{c.col_attr}')

    w.blank()
    with w.def_('__delitem__', ('self', 'idx')):
        if not cols:
            with w.block(f'if {type_id}(idx) is {int_id}:'):
                w.line('n = self._len')
                with w.block('if idx < 0:'):
                    w.line('idx += n')
                with w.block('if idx < 0 or idx >= n:'):
                    w.line(f'raise {idx_err_id}("Soa assignment index out of range")')
                w.line('self._len = n - 1')
            with w.block(f'elif {type_id}(idx) is {slice_id}:'):
                w.line('dummy = [None] * self._len')
                w.line('del dummy[idx]')
                w.line('self._len = len(dummy)')
            with w.block('else:'):
                with w.block(f'if isinstance(idx, {int_id}):'):
                    w.line('del self[int(idx)]')
                    w.line('return')
                w.line(
                    f'raise {type_err_id}(f"Soa indices must be integers or slices, not {{{type_id}(idx).__name__}}")',
                )
        else:
            for c in cols:
                w.line(f'del self.{c.col_attr}[idx]')


def _emit_mutations(w: PyWriter, cols: tuple[SoaCol, ...], refs: set[Ref]) -> None:
    type_id = add_ref(TYPE_GLOBAL, refs).ident
    obj_new_id = add_ref(OBJECT_NEW_GLOBAL, refs).ident
    idx_err_id = add_ref(INDEX_ERROR_GLOBAL, refs).ident
    type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
    len_e = _len_expr(cols)

    # append (view path outlined to _append_slow so both paths stay small and splice cleanly in HIR)
    w.blank()
    if not cols:
        with w.def_('append', ('self', 'item')):
            w.line(f'icls = {type_id}(item)')
            with w.block(f'if icls is not {OWNER_CLS_IDENT} and icls is not {SOA_VIEW_ATTR}:'):
                w.line(
                    f'raise {type_err_id}('
                    f'f"expected {{{OWNER_CLS_IDENT}.__qualname__}}, got {{icls.__qualname__}}")',
                )
            w.line('self._len += 1')
    else:
        with w.def_('append', ('self', 'item')):
            with w.block(f'if {type_id}(item) is {OWNER_CLS_IDENT}:'):
                for c in cols:
                    w.line(f'self.{c.col_attr}.append({c.encode_expr(f"item.{c.slot_name}")})')
                w.line('return')
            w.line('self._append_slow(item)')

        w.blank()
        with w.def_('_append_slow', ('self', 'item')):
            with w.block(f'if {type_id}(item) is {SOA_VIEW_ATTR}:'):
                w.line('src = item._soa')
                w.line('si = item._idx')
                for c in cols:
                    w.line(f'self.{c.col_attr}.append(src.{c.col_attr}[si])')
                w.line('return')
            w.line(
                f'raise {type_err_id}('
                f'f"expected {{{OWNER_CLS_IDENT}.__qualname__}}, got {{{type_id}(item).__qualname__}}")',
            )

    # extend
    w.blank()
    with w.def_('extend', ('self', 'items')):
        with w.block('if items.__class__ is self.__class__:'):
            if not cols:
                w.line('self._len += items._len')
            else:
                for c in cols:
                    w.line(f'self.{c.col_attr}.extend(items.{c.col_attr})')
            w.line('return')
        with w.block('for item in items:'):
            w.line('self.append(item)')

    # insert
    w.blank()
    with w.def_('insert', ('self', 'idx', 'item')):
        w.line(f'icls = {type_id}(item)')
        if not cols:
            with w.block(f'if icls is not {OWNER_CLS_IDENT} and icls is not {SOA_VIEW_ATTR}:'):
                w.line(
                    f'raise {type_err_id}('
                    f'f"expected {{{OWNER_CLS_IDENT}.__qualname__}}, got {{icls.__qualname__}}")',
                )
            w.line('self._len += 1')
        else:
            with w.block(f'if icls is {OWNER_CLS_IDENT}:'):
                for c in cols:
                    w.line(f'self.{c.col_attr}.insert(idx, {c.encode_expr(f"item.{c.slot_name}")})')
            with w.block(f'elif icls is {SOA_VIEW_ATTR}:'):
                w.line('src = item._soa')
                w.line('si = item._idx')
                for c in cols:
                    w.line(f'self.{c.col_attr}.insert(idx, src.{c.col_attr}[si])')
            with w.block('else:'):
                w.line(
                    f'raise {type_err_id}('
                    f'f"expected {{{OWNER_CLS_IDENT}.__qualname__}}, got {{icls.__qualname__}}")',
                )

    # materialize(idx) -> real owning dataclass instance (direct slot population, skips __post_init__)
    w.blank()
    with w.def_('materialize', ('self', 'idx')):
        w.line(f'n = {len_e}')
        with w.block('if idx < 0:'):
            w.line('idx += n')
        with w.block('if idx < 0 or idx >= n:'):
            w.line(f'raise {idx_err_id}("Soa index out of range")')
        if not cols:
            w.line(f'return {obj_new_id}({OWNER_CLS_IDENT})')
        else:
            setattr_id = add_ref(OBJECT_SETATTR_GLOBAL, refs).ident
            w.line(f'obj = {obj_new_id}({OWNER_CLS_IDENT})')
            for c in cols:
                w.line(f'{setattr_id}(obj, {c.slot_name!r}, {c.read_expr("self", "idx")})')
            w.line('return obj')

    # pop(idx=-1) -> materialized real dataclass instance (never a dangling view)
    w.blank()
    with w.def_('pop', ('self', 'idx=-1')):
        w.line(f'n = {len_e}')
        with w.block('if n == 0:'):
            w.line(f'raise {idx_err_id}("pop from empty Soa")')
        with w.block('if idx < 0:'):
            w.line('idx += n')
        with w.block('if idx < 0 or idx >= n:'):
            w.line(f'raise {idx_err_id}("pop index out of range")')
        if not cols:
            w.line('self._len = n - 1')
            w.line(f'return {obj_new_id}({OWNER_CLS_IDENT})')
        else:
            w.line('res = self.materialize(idx)')
            for c in cols:
                w.line(f'self.{c.col_attr}.pop(idx)')
            w.line('return res')

    # clear
    w.blank()
    with w.def_('clear', ('self',)):
        if not cols:
            w.line('self._len = 0')
        else:
            for c in cols:
                if c.typecode is not None:
                    w.line(f'del self.{c.col_attr}[:]')
                else:
                    w.line(f'self.{c.col_attr}.clear()')

    # copy
    w.blank()
    with w.def_('copy', ('self',)):
        w.line(f'out = {obj_new_id}(self.__class__)')
        if not cols:
            w.line('out._len = self._len')
        else:
            for c in cols:
                if c.typecode is not None:
                    w.line(f'out.{c.col_attr} = self.{c.col_attr}[:]')
                else:
                    w.line(f'out.{c.col_attr} = self.{c.col_attr}.copy()')
        w.line('return out')


def _emit_reverse(w: PyWriter, cols: tuple[SoaCol, ...], refs: set[Ref]) -> None:
    type_id = add_ref(TYPE_GLOBAL, refs).ident
    idx_err_id = add_ref(INDEX_ERROR_GLOBAL, refs).ident
    type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident

    w.blank()
    with w.def_('reverse', ('self',)):
        if cols:
            for c in cols:
                w.line(f'self.{c.col_attr}.reverse()')

    if cols:
        # Cold helper for large tail deletions (> 64) so `replace_reversed` stays Generic-free.
        w.blank()
        with w.def_('_shrink_tail', ('self', 'n')):
            for c in cols:
                w.line(f'del self.{c.col_attr}[n:]')

    w.blank()
    with w.def_('replace_reversed', ('self', 'src', 'n')):
        with w.block('if src.__class__ is not self.__class__:'):
            w.line(
                f'raise {type_err_id}('
                f'f"expected Soa({{{OWNER_CLS_IDENT}.__qualname__}}), got {{{type_id}(src).__qualname__}}")',
            )
        if not cols:
            with w.block('if n < 0 or n > src._len:'):
                w.line(f'raise {idx_err_id}("Soa slice length out of range")')
            w.line('self._len = n')
            return

        with w.block(f'if n < 0 or n > len(src.{cols[0].col_attr}):'):
            w.line(f'raise {idx_err_id}("Soa slice length out of range")')
        with w.block('if n == 0:'):
            for c in cols:
                w.line(f'self.{c.col_attr}.clear()')
            w.line('return')
        with w.block('if self is src:'):
            w.line(f'cur_s = len(self.{cols[0].col_attr})')
            with w.block('if n < cur_s:'):
                with w.block('if cur_s - n <= 64:'):
                    for i, c in enumerate(cols):
                        w.line(f'd{i} = self.{c.col_attr}')
                    with w.block('for _ in range(cur_s - n):'):
                        for i in range(len(cols)):
                            w.line(f'd{i}.pop()')
                with w.block('else:'):
                    w.line('self._shrink_tail(n)')
            for c in cols:
                w.line(f'self.{c.col_attr}.reverse()')
            w.line('return')

        w.line(f'cur = len(self.{cols[0].col_attr})')
        for i, c in enumerate(cols):
            w.line(f'd{i} = self.{c.col_attr}')
        for i, c in enumerate(cols):
            w.line(f's{i} = src.{c.col_attr}')

        with w.block('if n <= cur:'):
            w.line('j = n - 1')
            with w.block('for k in range(n):'):
                for i in range(len(cols)):
                    w.line(f'd{i}[k] = s{i}[j]')
                w.line('j -= 1')
            with w.block('if n < cur:'):
                with w.block('if cur - n <= 64:'):
                    with w.block('for _ in range(cur - n):'):
                        for i in range(len(cols)):
                            w.line(f'd{i}.pop()')
                with w.block('else:'):
                    w.line('self._shrink_tail(n)')
            w.line('return')

        w.line('j = n - 1')
        with w.block('for k in range(cur):'):
            for i in range(len(cols)):
                w.line(f'd{i}[k] = s{i}[j]')
            w.line('j -= 1')
        with w.block('while j >= 0:'):
            for i in range(len(cols)):
                w.line(f'd{i}.append(s{i}[j])')
            w.line('j -= 1')


def _emit_sequence_and_pickle(w: PyWriter, cols: tuple[SoaCol, ...], refs: set[Ref]) -> None:
    obj_new_id = add_ref(OBJECT_NEW_GLOBAL, refs).ident
    len_e = _len_expr(cols)

    w.blank()
    with w.def_('__add__', ('self', 'other')):
        with w.block('if other.__class__ is not self.__class__:'):
            w.line('return NotImplemented')
        w.line(f'out = {obj_new_id}(self.__class__)')
        if not cols:
            w.line('out._len = self._len + other._len')
        else:
            for c in cols:
                w.line(f'out.{c.col_attr} = self.{c.col_attr} + other.{c.col_attr}')
        w.line('return out')

    w.blank()
    with w.def_('__iter__', ('self',)):
        with w.block(f'for i in range({len_e}):'):
            w.line(f'yield {SOA_VIEW_ATTR}(self, i)')

    w.blank()
    with w.def_('__reversed__', ('self',)):
        with w.block(f'for i in range({len_e} - 1, -1, -1):'):
            w.line(f'yield {SOA_VIEW_ATTR}(self, i)')

    w.blank()
    with w.def_('__eq__', ('self', 'other')):
        with w.block('if self is other:'):
            w.line('return True')
        with w.block('if other.__class__ is self.__class__:'):
            if not cols:
                w.line('return self._len == other._len')
            else:
                with w.parens('return (', ')'):
                    for i, c in enumerate(cols):
                        suffix = ' and' if i < len(cols) - 1 else ''
                        w.line(f'self.{c.col_attr} == other.{c.col_attr}{suffix}')
        w.line('return NotImplemented')

    w.blank()
    with w.def_('__getstate__', ('self',)):
        if not cols:
            w.line('return (self._len,)')
        else:
            with w.parens('return (', ')'):
                for c in cols:
                    w.line(f'self.{c.col_attr},')

    w.blank()
    with w.def_('__setstate__', ('self', 'state')):
        if not cols:
            w.line('self._len = state[0]')
        else:
            for i, c in enumerate(cols):
                w.line(f'self.{c.col_attr} = state[{i}]')


def build_storage_class_op(plan: SoaPlan) -> AddClassOp:
    cols = plan.cols
    refs: set[Ref] = set()
    base_id = add_ref(SOA_BASE_GLOBAL, refs).ident

    w = PyWriter()
    with w.class_(SOA_STORAGE_ATTR, (base_id,)):
        w.line('__final__ = True')
        if not cols:
            w.line("__slots__ = ('_len',)")
        else:
            with w.parens('__slots__ = (', ')'):
                for c in cols:
                    w.line(f'{c.col_attr!r},')
        w.blank()

        _emit_init_and_len(w, cols, refs)
        _emit_getitem(w, cols, refs)
        _emit_setitem_and_delitem(w, cols, refs)
        _emit_mutations(w, cols, refs)
        _emit_reverse(w, cols, refs)
        _emit_sequence_and_pickle(w, cols, refs)

    return AddClassOp(
        SOA_STORAGE_ATTR,
        tuple(w.get_lines()),
        frozenset(refs),
        if_present='replace',
        finalize_hook=FINALIZE_SOA_STORAGE_GLOBAL,
        finalize_extra_args=(SOA_VIEW_ATTR,),
    )
