"""Human-readable text formatter for `paal.tools.c`'s mid-level C-IR."""
from .module import DataBytes
from .module import DataFloat
from .module import DataInt
from .module import DataItem
from .module import DataSymRef
from .module import DataZero
from .module import IrBlock
from .module import IrFunction
from .module import IrGlobal
from .module import IrModule
from .module import IrTypeDef
from .ops import Alloca
from .ops import AtomicCas
from .ops import AtomicFence
from .ops import AtomicLoad
from .ops import AtomicRmw
from .ops import AtomicStore
from .ops import BinOp
from .ops import Blit
from .ops import Branch
from .ops import Call
from .ops import Cast
from .ops import CmpOp
from .ops import Copy
from .ops import DbgLoc
from .ops import DynAlloca
from .ops import FloatConst
from .ops import IntConst
from .ops import IrInst
from .ops import IrTerm
from .ops import IrValue
from .ops import Jump
from .ops import Load
from .ops import Phi
from .ops import PtrAdd
from .ops import ReadTp
from .ops import Reg
from .ops import Return
from .ops import Store
from .ops import Switch
from .ops import SymAddr
from .ops import UnaryOp
from .ops import Unreachable
from .ops import VaArg
from .ops import VaStart
from .ops import ZeroMem


##


def format_value(v: IrValue) -> str:
    if isinstance(v, Reg):
        return f'%{v.name}'

    if isinstance(v, IntConst):
        return f'{v.value}:{v.ty.format()}'

    if isinstance(v, FloatConst):
        return f'{v.value!r}:{v.ty.format()}'

    if isinstance(v, SymAddr):
        pref = ('extern ' if v.extern else '') + ('thread ' if v.thread_local else '')
        return f'{pref}${v.name}'

    return repr(v)


def format_inst(inst: IrInst) -> str:
    if isinstance(inst, Alloca):
        return f'%{inst.result.name} = alloca size={inst.size} align={inst.align}'

    if isinstance(inst, DynAlloca):
        return f'%{inst.result.name} = dynalloca size={format_value(inst.size)} align={inst.align}'

    if isinstance(inst, Load):
        vol = ' volatile' if inst.volatile else ''
        return f'%{inst.result.name} = load.{inst.load_ty.format()}{vol} {format_value(inst.addr)}'

    if isinstance(inst, Store):
        vol = ' volatile' if inst.volatile else ''
        return f'store.{inst.store_ty.format()}{vol} {format_value(inst.value)}, {format_value(inst.addr)}'

    if isinstance(inst, Blit):
        return f'blit {format_value(inst.dst)}, {format_value(inst.src)}, {inst.size}'

    if isinstance(inst, ZeroMem):
        return f'zeromem {format_value(inst.dst)}, {inst.size}'

    if isinstance(inst, BinOp):
        lhs_s = format_value(inst.lhs)
        rhs_s = format_value(inst.rhs)
        return f'%{inst.result.name} = {inst.op.value}.{inst.result.ty.format()} {lhs_s}, {rhs_s}'

    if isinstance(inst, UnaryOp):
        return f'%{inst.result.name} = {inst.op.value}.{inst.result.ty.format()} {format_value(inst.operand)}'

    if isinstance(inst, CmpOp):
        return f'%{inst.result.name} = cmp.{inst.pred.value} {format_value(inst.lhs)}, {format_value(inst.rhs)}'

    if isinstance(inst, Cast):
        kind = 'boolcast' if inst.to_bool else 'cast'
        return f'%{inst.result.name} = {kind}.{inst.dst_ty.format()} {format_value(inst.src)}'

    if isinstance(inst, PtrAdd):
        return f'%{inst.result.name} = ptradd {format_value(inst.base)}, {format_value(inst.offset)}'

    if isinstance(inst, Copy):
        return f'%{inst.result.name} = copy {format_value(inst.src)}'

    if isinstance(inst, Call):
        args_s = ', '.join(f'{a.ty.format()} {format_value(a.value)}' for a in inst.args)
        head = f'%{inst.result.name} = ' if inst.result is not None else ''
        return f'{head}call.{inst.ret_ty.format()} {format_value(inst.callee)}({args_s})'

    if isinstance(inst, Phi):
        inc = ', '.join(f'@{lbl}: {format_value(v)}' for lbl, v in inst.incoming)
        return f'%{inst.result.name} = phi.{inst.result.ty.format()} [{inc}]'

    if isinstance(inst, VaStart):
        return f'vastart {format_value(inst.ap)}'

    if isinstance(inst, VaArg):
        return f'%{inst.result.name} = vaarg.{inst.arg_ty.format()} {format_value(inst.ap)}'

    if isinstance(inst, AtomicLoad):
        vol = ' volatile' if inst.volatile else ''
        return f'%{inst.result.name} = atomic.load.{inst.load_ty.format()}{vol} {format_value(inst.addr)}'

    if isinstance(inst, AtomicStore):
        vol = ' volatile' if inst.volatile else ''
        return f'atomic.store.{inst.store_ty.format()}{vol} {format_value(inst.value)}, {format_value(inst.addr)}'

    if isinstance(inst, AtomicRmw):
        val_s = format_value(inst.value)
        return f'%{inst.result.name} = atomic.{inst.op.value}.{inst.val_ty.format()} {format_value(inst.addr)}, {val_s}'

    if isinstance(inst, AtomicCas):
        args_s = f'{format_value(inst.addr)}, {format_value(inst.expected_ptr)}, {format_value(inst.desired)}'
        return f'%{inst.result.name} = atomic.cas.{inst.val_ty.format()} {args_s}'

    if isinstance(inst, AtomicFence):
        return f'atomic.fence {inst.order.name.lower()}'

    if isinstance(inst, ReadTp):
        return f'%{inst.result.name} = readtp'

    if isinstance(inst, DbgLoc):
        return f'dbgloc {inst.line}, {inst.col}'

    return repr(inst)


def format_term(term: IrTerm) -> str:
    if isinstance(term, Jump):
        return f'jmp @{term.target}'

    if isinstance(term, Branch):
        return f'br {format_value(term.cond)}, @{term.if_true}, @{term.if_false}'

    if isinstance(term, Switch):
        cases = ', '.join(f'{val} -> @{lbl}' for val, lbl in term.cases)
        return f'switch {format_value(term.value)} [{cases}], default @{term.default}'

    if isinstance(term, Return):
        return 'ret' if term.value is None else f'ret {format_value(term.value)}'

    if isinstance(term, Unreachable):
        return 'unreachable'

    return repr(term)


def _format_data_item(item: DataItem) -> str:
    if isinstance(item, DataZero):
        return f'zero {item.size}'

    if isinstance(item, DataBytes):
        return f'bytes {item.data!r}'

    if isinstance(item, DataInt):
        return f'i{item.size * 8} {item.value}'

    if isinstance(item, DataFloat):
        return f'f{item.size * 8} {item.value!r}'

    if isinstance(item, DataSymRef):
        return f'${item.symbol} + {item.offset}' if item.offset else f'${item.symbol}'

    return repr(item)


def format_typedef(td: IrTypeDef) -> str:
    kind = 'union' if td.is_union else 'struct'
    if td.is_union and td.variants:
        vstrs = [
            '{ ' + ', '.join(f'{f.ty.format()}[{f.count}]' if f.count != 1 else f.ty.format() for f in v) + ' }'
            for v in td.variants
        ]
        return f'type %{td.name} = {kind} align={td.align} size={td.size} {{ {" ".join(vstrs)} }}'
    fields = ', '.join(f'{f.ty.format()}[{f.count}]' if f.count != 1 else f.ty.format() for f in td.fields)
    return f'type %{td.name} = {kind} align={td.align} size={td.size} {{ {fields} }}'


def format_global(g: IrGlobal) -> str:
    ro = ' readonly' if g.readonly else ''
    items = ', '.join(_format_data_item(i) for i in g.items)
    return f'{g.linkage.value}{ro} global ${g.name} align={g.align} = {{ {items} }}'


def format_block(blk: IrBlock) -> str:
    lines = [f'@{blk.label}:']
    for inst in blk.insts:
        lines.append(f'    {format_inst(inst)}')
    lines.append(f'    {format_term(blk.term)}')
    return '\n'.join(lines)


def format_function(fn: IrFunction) -> str:
    params = [f'{p.ty.format()} %{p.name}' for p in fn.params]
    if fn.vararg:
        params.append('...')
    lines = [f'{fn.linkage.value} fn {fn.ret_ty.format()} ${fn.name}({", ".join(params)}) {{']
    for blk in fn.blocks:
        lines.append(format_block(blk))
    lines.append('}')
    return '\n'.join(lines)


def format_module(mod: IrModule) -> str:
    parts: list[str] = [f'; module {mod.name} target={mod.target.name}']
    for td in mod.typedefs:
        parts.append(format_typedef(td))
    for g in mod.globals_:
        parts.append(format_global(g))
    for fn in mod.functions:
        parts.append(format_function(fn))
    return '\n\n'.join(parts) + '\n'
