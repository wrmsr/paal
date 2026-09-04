import dataclasses as dc
import re
import typing as ta

from .errors import QbeError
from .hir import BranchTerm
from .hir import HirBlock
from .hir import HirFunction
from .hir import HirOp
from .hir import JumpTerm
from .hir import ReturnTerm
from .hir import UnsupportedTerm
from .hir import Value
from .hir import ValueType
from .opcodes import QBE_REJECTED_HIR_OPS


##


@dc.dataclass(frozen=True)
class QbeModule:
    text: str


##


_SAFE_NAME_RE = re.compile(r'[^a-zA-Z0-9_.]')


def _safe_symbol(name: str) -> str:
    ret = _SAFE_NAME_RE.sub('_', name)
    if not ret:
        return 'anonymous'
    if ret[0].isdigit():
        return f'f_{ret}'
    return ret


def _value_ref(value: Value) -> str:
    return f'%v{value.id}'


def _qbe_type(value_type: ValueType) -> str:
    if value_type == ValueType.BOOL:
        return 'w'
    if value_type == ValueType.PYOBJECT:
        return 'l'
    msg = f'cannot lower value type to QBE: {value_type.value}'
    raise QbeError(msg)


def _attr(op: HirOp, name: str) -> object:
    for key, value in op.attrs:
        if key == name:
            return value
    msg = f'op {op.name} has no attr {name}'
    raise QbeError(msg)


class QbeRenderer:
    def __init__(self, hir: HirFunction) -> None:
        super().__init__()

        self._hir = hir
        self._lines: list[str] = []
        self._pred_args = self._collect_pred_args()

    def _collect_pred_args(self) -> dict[int, list[tuple[int, tuple[Value, ...]]]]:
        ret: dict[int, list[tuple[int, tuple[Value, ...]]]] = {block.source_offset: [] for block in self._hir.blocks}
        for block in self._hir.blocks:
            term = block.term
            if isinstance(term, JumpTerm):
                ret[term.target].append((block.source_offset, term.args))
            elif isinstance(term, BranchTerm):
                ret[term.true_target].append((block.source_offset, term.true_args))
                ret[term.false_target].append((block.source_offset, term.false_args))
            elif isinstance(term, ReturnTerm | UnsupportedTerm):
                pass
        return ret

    def _emit(self, line: str = '') -> None:
        self._lines.append(line)

    def _render_phi(self, block: HirBlock) -> None:
        pred_args = self._pred_args[block.source_offset]
        if not block.params:
            return
        if not pred_args:
            msg = f'QBE block {block.name} has params but no predecessors'
            raise QbeError(msg)
        for idx, param in enumerate(block.params):
            typ = _qbe_type(param.typ)
            pieces = []
            for pred_offset, args in pred_args:
                if idx >= len(args):
                    msg = f'edge {pred_offset}->{block.source_offset} is missing arg {idx}'
                    raise QbeError(msg)
                pieces.append(f'@b{pred_offset} {_value_ref(args[idx])}')
            self._emit(f'\t{_value_ref(param)} ={typ} phi {", ".join(pieces)}')

    def _render_op(self, op: HirOp) -> None:
        if op.name in QBE_REJECTED_HIR_OPS:
            msg = f'HIR op {op.name} at offset {op.offset} is not part of the v1 QBE projection'
            raise QbeError(msg)
        if op.result is None:
            msg = f'HIR op {op.name} without result is not lowerable yet'
            raise QbeError(msg)

        result = _value_ref(op.result)
        typ = _qbe_type(op.result.typ)

        if op.name == 'const':
            index = int(ta.cast(int, _attr(op, 'index')))
            self._emit(f'\t{result} ={typ} call $pyssa_const_index(w {index})')
        elif op.name == 'small_int':
            value = int(ta.cast(int, _attr(op, 'value')))
            self._emit(f'\t{result} ={typ} call $pyssa_const_small_int(w {value})')
        elif op.name == 'py_binary_op':
            oparg = int(ta.cast(int, _attr(op, 'oparg')))
            lhs, rhs = op.args
            self._emit(f'\t{result} ={typ} call $pyssa_binary_op(w {oparg}, l {_value_ref(lhs)}, l {_value_ref(rhs)})')
        elif op.name == 'py_compare_op':
            oparg = int(ta.cast(int, _attr(op, 'oparg')))
            lhs, rhs = op.args
            helper = '$pyssa_compare_bool' if op.result.typ == ValueType.BOOL else '$pyssa_compare_obj'
            self._emit(f'\t{result} ={typ} call {helper}(w {oparg}, l {_value_ref(lhs)}, l {_value_ref(rhs)})')
        elif op.name == 'py_to_bool':
            (obj,) = op.args
            self._emit(f'\t{result} ={typ} call $pyssa_to_bool(l {_value_ref(obj)})')
        elif op.name == 'py_unary_op':
            (obj,) = op.args
            op_name = str(_attr(op, 'op'))
            self._emit(f'\t{result} ={typ} call $pyssa_unary_op(l ${op_name}, l {_value_ref(obj)})')
        elif op.name == 'py_is_op':
            lhs, rhs = op.args
            invert = 1 if bool(_attr(op, 'invert')) else 0
            self._emit(f'\t{result} ={typ} call $pyssa_is_op(w {invert}, l {_value_ref(lhs)}, l {_value_ref(rhs)})')
        elif op.name == 'py_is_none':
            (obj,) = op.args
            self._emit(f'\t{result} ={typ} call $pyssa_is_none(l {_value_ref(obj)})')
        elif op.name == 'bool_not':
            (obj,) = op.args
            self._emit(f'\t{result} ={typ} ceqw {_value_ref(obj)}, 0')
        else:
            msg = f'unsupported HIR op for QBE at offset {op.offset}: {op.name}'
            raise QbeError(msg)

    def _render_term(self, term: object) -> None:
        if isinstance(term, JumpTerm):
            self._emit(f'\tjmp @b{term.target}')
        elif isinstance(term, BranchTerm):
            self._emit(f'\tjnz {_value_ref(term.cond)}, @b{term.true_target}, @b{term.false_target}')
        elif isinstance(term, ReturnTerm):
            if term.value.typ != ValueType.PYOBJECT:
                msg = f'QBE v1 can only return PyObject values, got {term.value.typ.value}'
                raise QbeError(msg)
            self._emit(f'\tret {_value_ref(term.value)}')
        elif isinstance(term, UnsupportedTerm):
            msg = f'cannot lower unsupported HIR terminator: {term.reason}'
            raise QbeError(msg)
        else:
            msg = f'unknown HIR terminator: {term!r}'
            raise QbeError(msg)

    def _render_block(self, block: HirBlock) -> None:
        self._emit(f'@b{block.source_offset}')
        self._render_phi(block)
        for op in block.ops:
            self._render_op(op)
        self._render_term(block.term)

    def render(self) -> QbeModule:
        name = _safe_symbol(self._hir.qualname)
        params = ', '.join(f'l {_value_ref(arg)}' for arg in self._hir.args)
        self._emit(f'function l ${name}({params}) {{')
        for block in self._hir.blocks:
            self._render_block(block)
        self._emit('}')
        return QbeModule('\n'.join(self._lines) + '\n')


def render_qbe(hir: HirFunction) -> QbeModule:
    return QbeRenderer(hir).render()
