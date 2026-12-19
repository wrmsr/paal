"""
Record constructors planned from recorded callees: a NamedTuple or dataclass built in place.

Planned from what the first tier recorded (paal.feedback), for any engine: each plan says what a guarded fast path
at one instruction may assume, and nothing about how an engine lowers it.
"""
import ctypes as ct
import struct
import sys
import types
import typing as ta

from .. import _rt
from ..bytecode.codeattrs import code_freevars
from ..bytecode.codeattrs import code_instructions
from ..bytecode.codeattrs import code_varnames
from ..bytecode.codeattrs import has_cellvars
from ..bytecode.codeattrs import has_freevars
from ..bytecode.decoding import DecodedCode
from ..feedback import CALLEE_OPS
from ..feedback import Readout
from ..utils import dataclasses as dc
from .caches import RecordCtor


##


_PACK_Q = struct.Struct('<q').pack_into


def _pack_i64s(vals: list[int]) -> bytearray:
    buf = bytearray(len(vals) * 8)
    for i, v in enumerate(vals):
        _PACK_Q(buf, i * 8, v)
    return buf


def _namedtuple_new(cls: type) -> types.FunctionType | None:
    # cls's generated NamedTuple __new__, recognized by structure, not name (docs/45): a strict tuple subclass of
    # metaclass type, with no __init__ of its own, defining `__new__ = lambda _cls, a, b: _tuple_new(_cls, (a, b))` -
    # positional parameters only, its namespace's _tuple_new being tuple.__new__, its body exactly that one call.

    if (
            type(cls) is not type or
            not issubclass(cls, tuple) or
            cls is tuple or
            cls.__init__ is not object.__init__
    ):
        return None

    fn = getattr(cls.__dict__.get('__new__'), '__func__', None)
    if type(fn) is not types.FunctionType or fn.__globals__.get('_tuple_new') is not tuple.__new__:
        return None

    code = fn.__code__
    if code.co_flags & 0x0C or code.co_kwonlyargcount or code.co_posonlyargcount or fn.__kwdefaults__:
        return None  # (no *args / **kwargs, keyword-only or positional-only parameters)

    if (
            code.co_names != ('_tuple_new',) or has_cellvars(code) or has_freevars(code) or
            code.co_nlocals != code.co_argcount
    ):
        return None

    params = code_varnames(code)[:code.co_argcount]
    want = [
        'RESUME',
        'LOAD_GLOBAL',
        *(['LOAD_FAST'] * len(params)),
        'BUILD_TUPLE',
        'CALL',
        'RETURN_VALUE',
    ]
    seen: list[str] = []
    loaded: list[str] = []

    for ins in code_instructions(code):
        if ins.opname in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
            seen.append('LOAD_FAST')
            loaded.append(ins.argval)

        elif ins.opname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
            seen += ['LOAD_FAST', 'LOAD_FAST']
            loaded += list(ins.argval)

        elif ins.opname == 'BUILD_TUPLE' and ins.arg != len(params) - 1:
            return None

        elif ins.opname == 'CALL' and ins.arg != 2:
            return None

        else:
            seen.append(ins.opname)

    if seen != want or loaded != list(params):
        return None

    return fn


@dc.dataclass(frozen=True, slots=True)
class _FieldStore:
    # one store of a recognized __init__: the field, and its value - an argument (its index) or a code constant
    field: str
    arg: int
    const: object = dc.field(default=None) | dc.field_options(repr_fn='short')


def _called_as_type(cls: type) -> bool:
    """Whether `cls`'s metaclass calls it as `type` does: it has no `__call__` of its own anywhere above `type`."""

    meta_mro = type(cls).__mro__
    return all('__call__' not in k.__dict__ for k in meta_mro if k is not type and k is not object)


def _dict_store_init(cls: type) -> tuple[types.FunctionType, list[_FieldStore]] | None:
    # cls's __init__ when all it does is store its arguments into the instance's own dict (docs/87) - the shape a
    # dataclass library generates for fields that properties of the same names read back:
    #     d = self.__dict__
    #     d['f'] = f
    # and nothing else. object's own __new__, not abstract, no __post_init__ - as `_dataclass_init` asks.

    if getattr(cls, '__new__') is not object.__new__:
        return None
    if getattr(cls, '__abstractmethods__', None) or hasattr(cls, '__post_init__'):
        return None

    fn = cls.__dict__.get('__init__')
    if type(fn) is not types.FunctionType:
        return None

    code = fn.__code__
    if code.co_flags & 0x0C or code.co_kwonlyargcount or code.co_posonlyargcount or fn.__kwdefaults__:
        return None
    if has_freevars(code) or has_cellvars(code) or code.co_nlocals != code.co_argcount + 1 or code.co_argcount < 2:
        return None

    varnames = code_varnames(code)
    params = list(varnames[:code.co_argcount])
    held = varnames[code.co_argcount]
    self_name, args = params[0], params[1:]
    ins = [i for i in code_instructions(code) if i.opname not in ('RESUME', 'NOP')]
    loads = ('LOAD_FAST', 'LOAD_FAST_BORROW')
    pairs = ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW')
    if (
            len(ins) < 5 or
            ins[-1].opname != 'RETURN_VALUE' or
            ins[-2].opname not in ('LOAD_CONST', 'LOAD_COMMON_CONSTANT') or
            ins[-2].argval is not None
    ):
        return None

    if (
            ins[0].opname not in loads or
            ins[0].argval != self_name or
            ins[1].opname != 'LOAD_ATTR' or
            ins[1].argval != '__dict__' or
            ins[2].opname != 'STORE_FAST' or
            ins[2].argval != held
    ):
        return None

    body = ins[3:-2]
    stores: list[_FieldStore] = []
    k = 0
    while k < len(body):
        b = body[k:k + 4]
        if b[0].opname in pairs and len(b) >= 3:
            value, where = b[0].argval
            rest = b[1:3]
            k += 3

        elif b[0].opname in loads and len(b) >= 4 and b[1].opname in loads:
            value, where = b[0].argval, b[1].argval
            rest = b[2:4]
            k += 4

        else:
            return None

        if (
                value not in args or
                where != held or
                rest[0].opname != 'LOAD_CONST' or
                type(rest[0].argval) is not str or
                rest[1].opname != 'STORE_SUBSCR'
        ):
            return None

        stores.append(_FieldStore(sys.intern(rest[0].argval), args.index(value)))

    if not stores or len({st.field for st in stores}) != len(stores):
        return None
    return fn, stores


def _dataclass_init(cls: type) -> tuple[types.FunctionType, list[_FieldStore], ta.Any, bool] | None:
    # cls's __init__ when it only stores fields (docs/45), recognized by structure - the dataclass-generated shape, or a
    # hand-written one alike: `__dataclass_builtins_object__.__setattr__(self, 'f', a)` from a closure cell holding
    # object (stdlib frozen), `<cell>(self, 'f', a)` from a closure cell holding object.__setattr__ (omcore frozen),
    # or `self.f = a` / `self.f = CONST` - and nothing else. No __post_init__ (raising, its traceback would lose
    # __init__'s frame), object's own __new__, not abstract. Returns (the function, its stores in order, the frozen
    # form's cell, whether that cell holds object.__setattr__ directly).

    if getattr(cls, '__new__') is not object.__new__:
        return None
    if getattr(cls, '__abstractmethods__', None) or hasattr(cls, '__post_init__'):
        return None

    fn = cls.__dict__.get('__init__')
    if type(fn) is not types.FunctionType:
        return None

    code = fn.__code__
    if code.co_flags & 0x0C or code.co_kwonlyargcount or code.co_posonlyargcount or fn.__kwdefaults__:
        return None

    params = list(code_varnames(code)[:code.co_argcount])
    if len(params) < 1 or code.co_nlocals != code.co_argcount:
        return None

    ins = [i for i in code_instructions(code) if i.opname not in ('COPY_FREE_VARS', 'RESUME', 'NOP')]
    if (
            len(ins) < 2 or
            ins[-1].opname != 'RETURN_VALUE' or
            ins[-2].opname not in ('LOAD_CONST', 'LOAD_COMMON_CONSTANT')
    ):
        return None
    if ins[-2].argval is not None:
        return None

    body = ins[:-2]
    loads = ('LOAD_FAST', 'LOAD_FAST_BORROW')
    pairs = ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW')
    self_name, args = params[0], params[1:]
    stores: list[_FieldStore] = []
    frozen: str | None = None
    setattr_cell_name: str | None = None

    k = 0
    while k < len(body):
        b = body[k:k + 7]
        if b[0].opname == 'LOAD_DEREF' and b[0].argval == '__dataclass_builtins_object__':
            if (
                    frozen not in (None, 'object') or
                    len(b) < 7 or
                    b[1].opname != 'LOAD_ATTR' or
                    b[1].argval != '__setattr__' or
                    b[2].opname not in loads or
                    b[2].argval != self_name or
                    b[3].opname != 'LOAD_CONST' or
                    not isinstance(b[3].argval, str) or
                    b[5].opname != 'CALL' or
                    b[5].arg != 3 or
                    b[6].opname != 'POP_TOP'
            ):
                return None

            if b[4].opname in loads and b[4].argval in args:
                stores.append(_FieldStore(sys.intern(b[3].argval), args.index(b[4].argval)))

            elif b[4].opname in ('LOAD_CONST', 'LOAD_SMALL_INT', 'LOAD_COMMON_CONSTANT'):
                stores.append(_FieldStore(sys.intern(b[3].argval), -1, b[4].argval))

            else:
                return None

            frozen = 'object'
            k += 7

        elif b[0].opname == 'LOAD_DEREF' and len(b) >= 7 and b[1].opname == 'PUSH_NULL':
            if (
                    frozen not in (None, 'setattr') or
                    (setattr_cell_name is not None and b[0].argval != setattr_cell_name) or
                    b[2].opname not in loads or
                    b[2].argval != self_name or
                    b[3].opname != 'LOAD_CONST' or
                    not isinstance(b[3].argval, str) or
                    b[5].opname != 'CALL' or
                    b[5].arg != 3 or
                    b[6].opname != 'POP_TOP'
            ):
                return None

            if b[4].opname in loads and b[4].argval in args:
                stores.append(_FieldStore(sys.intern(b[3].argval), args.index(b[4].argval)))

            elif b[4].opname in ('LOAD_CONST', 'LOAD_SMALL_INT', 'LOAD_COMMON_CONSTANT'):
                stores.append(_FieldStore(sys.intern(b[3].argval), -1, b[4].argval))

            else:
                return None

            frozen = 'setattr'
            setattr_cell_name = b[0].argval
            k += 7

        elif frozen in ('object', 'setattr'):
            return None

        elif b[0].opname in pairs and len(b) >= 2 and b[1].opname == 'STORE_ATTR':
            if b[0].argval[1] != self_name or b[0].argval[0] not in args:
                return None
            frozen = 'plain'
            stores.append(_FieldStore(sys.intern(b[1].argval), args.index(b[0].argval[0])))
            k += 2

        elif (
                b[0].opname in ('LOAD_CONST', 'LOAD_SMALL_INT', 'LOAD_COMMON_CONSTANT') and
                len(b) >= 3 and
                b[1].opname in loads and
                b[1].argval == self_name and
                b[2].opname == 'STORE_ATTR'
        ):
            frozen = 'plain'
            # (LOAD_CONST's value is the code's own constant; LOAD_SMALL_INT / LOAD_COMMON_CONSTANT are immortal)
            stores.append(_FieldStore(sys.intern(b[2].argval), -1, b[0].argval))
            k += 3

        else:
            return None

    if not stores or len({st.field for st in stores}) != len(stores):
        return None
    cell = None
    is_setattr = False
    if frozen == 'object':
        cells = dict(zip(code_freevars(code), fn.__closure__ or ()))
        cell = cells.get('__dataclass_builtins_object__')
        if cell is None or cell.cell_contents is not object:
            return None

    elif frozen == 'setattr':
        cells = dict(zip(code_freevars(code), fn.__closure__ or ()))
        cell = cells.get(setattr_cell_name or '')
        try:
            held = cell.cell_contents if cell is not None else None
        except ValueError:
            return None

        if held is not object.__setattr__:
            return None
        is_setattr = True

    elif has_freevars(code):
        return None

    return fn, stores, cell, is_setattr


def plan_record_ctors(
        decoded: DecodedCode,
        fb: Readout,
        *,
        extended: bool = False,
) -> tuple[dict[int, RecordCtor], list[object]]:
    # CALL sites whose recorded callee was always one NamedTuple class, called with exactly its fields positionally
    # (docs/45): constructed directly - escape analysis's first step (docs/46)
    #
    # `extended` (docs/87; an engine whose code holds a plan's `meta_addr` / `meta_version` too): also a class
    # whose metaclass is not `type` but calls it as `type` does, and an `__init__` that stores its arguments
    # through the instance's dict.

    readout = fb.readout()
    out: dict[int, RecordCtor] = {}
    keep: list[object] = []

    for instr in decoded.instrs:
        if instr.opinfo.name != 'CALL':
            continue

        site = readout.get(instr.offset)
        if site is None or site.op not in CALLEE_OPS or not site.operands:
            continue

        cls = site.operands[0].type
        if cls is None or site.operands[0].instance:
            continue  # (an instance of the class called - its __call__, docs/71 - is not the class called)

        meta_addr = meta_version = 0
        if type(cls) is not type:
            # (a class of another metaclass: one that calls it as `type` does, for as long as that metaclass is as
            # it is - which the plan says, for the code made from it to hold to)
            if not extended or not isinstance(cls, type) or not _called_as_type(cls):
                continue
            meta_addr, meta_version = id(type(cls)), _rt.type_version(type(cls))
            if not meta_version:
                continue
            keep.append(type(cls))

        if (fn := _namedtuple_new(cls)) is not None:
            if fn.__code__.co_argcount != instr.oparg + 1 or (version := _rt.type_version(cls)) == 0:
                continue
            out[instr.offset] = RecordCtor(id(cls), version, instr.oparg, id(fn), id(fn.__code__))
            keep += [cls, fn, fn.__code__]

        elif (
                extended and
                (by_dict := _dict_store_init(cls)) is not None and
                by_dict[0].__code__.co_argcount == instr.oparg + 1
        ):
            # each store planned as the instance's own value of the name is read (_rt.plan_own_value): its place
            # among the inline values, whatever the class has of the name
            init, field_stores = by_dict
            places = [_rt.plan_own_value(cls, st.field) for st in field_stores]
            if any(p is None for p in places) or len({p[0] for p in places if p is not None}) != 1:
                continue
            placed: list[int] = []
            for st, place in zip(field_stores, ta.cast('list[tuple[int, int, int]]', places)):
                placed += [place[1] << 2, st.arg]
            stores = _pack_i64s(placed)
            fmap = (
                tuple(
                    (place[1], st.arg)
                    for st, place in zip(field_stores, ta.cast('list[tuple[int, int, int]]', places))
                )
                if all(st.arg >= 0 for st in field_stores) else ()
            )
            fnames = frozenset(st.field for st in field_stores)
            out[instr.offset] = RecordCtor(
                id(cls),
                ta.cast('tuple', places[0])[0],
                len(field_stores),
                id(init),
                id(init.__code__),
                kind='dataclass',
                stores_addr=ct.addressof(ct.c_char.from_buffer(stores)),
                meta_addr=meta_addr,
                meta_version=meta_version,
                field_map=fmap,
                field_names=fnames,
                init_fn=init,
            )
            keep += [cls, init, init.__code__, stores]

        elif (dc_init := _dataclass_init(cls)) is not None and dc_init[0].__code__.co_argcount == instr.oparg + 1:
            # a dataclass, or an __init__ of its shape (docs/45): each field's store planned into a fresh instance, all
            # at one type version - two words each (see ll_new_dataclass)
            init, field_stores, cell, is_setattr = dc_init
            planned = [_rt.plan_field_store(cls, st.field, cell is not None) for st in field_stores]
            if any(p is None for p in planned) or len({p[1] for p in planned if p is not None}) != 1:
                continue
            words: list[int] = []
            for st, p in zip(field_stores, ta.cast('list[tuple[str, int, int]]', planned)):
                kind_bits = (p[0] == 'slot') | (2 if st.arg < 0 else 0)
                words += [(p[2] << 2) | kind_bits, st.arg if st.arg >= 0 else id(st.const)]

            stores = _pack_i64s(words)
            cell_addr = (id(cell) | (1 if is_setattr else 0)) if cell is not None else 0
            fmap = (
                tuple((p[2], st.arg) for st, p in zip(field_stores, ta.cast('list[tuple[str, int, int]]', planned)))
                if all(st.arg >= 0 for st in field_stores) else ()
            )
            fnames = frozenset(st.field for st in field_stores)
            out[instr.offset] = RecordCtor(
                id(cls),
                ta.cast('tuple', planned[0])[1],
                len(field_stores),
                id(init),
                id(init.__code__),
                kind='dataclass',
                stores_addr=ct.addressof(ct.c_char.from_buffer(stores)),
                cell_addr=cell_addr,
                meta_addr=meta_addr,
                meta_version=meta_version,
                field_map=fmap,
                field_names=fnames,
                init_fn=init,
            )
            keep += [cls, init, init.__code__, stores, cell, *(st.const for st in field_stores if st.arg < 0)]

    return out, keep
