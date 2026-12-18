# ruff: noqa: SLF001
import io
import typing as ta

from .symbols import TypeInfo
from .types import AnnotatedType
from .types import AnyType
from .types import CallableType
from .types import Instance
from .types import LiteralType
from .types import NoneType
from .types import ParamSpecType
from .types import TupleType
from .types import Type
from .types import TypeAliasType
from .types import TypeType
from .types import TypeVarTupleType
from .types import TypeVarType
from .types import UnboundType
from .types import UninhabitedType
from .types import UnionType
from .types import UnpackType
from .visitors import TypeVisitor


##


class TypeStrVisitor(TypeVisitor[None]):
    def __init__(self, out: io.StringIO) -> None:
        super().__init__()

        self._out = out

    def write_list(self, typs: ta.Iterable[Type]) -> None:
        for i, typ in enumerate(typs):
            if i:
                self._out.write(', ')
            typ.accept(self)

    def visit_type_alias_type(self, typ: TypeAliasType) -> None:
        if typ.alias is None:
            self._out.write('<alias>')
        elif typ.args:
            self._out.write(typ.alias._fullname)
            self._out.write('[')
            self.write_list(typ.args)
            self._out.write(']')
        else:
            self._out.write(typ.alias._fullname)

    def visit_annotated_type(self, typ: AnnotatedType) -> None:
        self._out.write('Annotated[')
        typ.item.accept(self)
        self._out.write(', ...]')

    def visit_type_var(self, typ: TypeVarType) -> None:
        self._out.write(typ.name)

    def visit_param_spec(self, typ: ParamSpecType) -> None:
        self._out.write(typ.name)

    def visit_type_var_tuple(self, typ: TypeVarTupleType) -> None:
        self._out.write(typ.name)

    def visit_unbound_type(self, typ: UnboundType) -> None:
        if typ.args:
            self._out.write(typ.name)
            self._out.write('?[')
            self.write_list(typ.args)
            self._out.write(']')
        else:
            self._out.write(typ.name)
            self._out.write('?')

    def visit_unpack_type(self, typ: UnpackType) -> None:
        self._out.write('Unpack[')
        typ.type.accept(self)
        self._out.write(']')

    def visit_any(self, typ: AnyType) -> None:
        self._out.write('Any')

    def visit_uninhabited_type(self, typ: UninhabitedType) -> None:
        self._out.write('Never')

    def visit_none_type(self, typ: NoneType) -> None:
        self._out.write('None')

    def visit_instance(self, typ: Instance) -> None:
        self._out.write(typ.type._fullname)
        if typ.args:
            self._out.write('[')
            self.write_list(typ.args)
            self._out.write(']')

    def visit_callable_type(self, typ: CallableType) -> None:
        if typ.is_ellipsis_args:
            self._out.write('def (...) -> ')
            typ.ret_type.accept(self)
        else:
            self._out.write('def (')
            self.write_list(typ.arg_types)
            self._out.write(') -> ')
            typ.ret_type.accept(self)

    def visit_tuple_type(self, typ: TupleType) -> None:
        if typ.items:
            self._out.write('tuple[')
            self.write_list(typ.items)
            self._out.write(']')
        else:
            self._out.write('tuple[()]')

    def visit_literal_type(self, typ: LiteralType) -> None:
        if typ.fallback.type._is_enum and isinstance(typ.value, str):
            self._out.write('Literal[')
            self._out.write(typ.fallback.type._fullname)
            self._out.write('.')
            self._out.write(typ.value)
            self._out.write(']')
        else:
            self._out.write('Literal[')
            self._out.write(repr(typ.value))
            self._out.write(']')

    def visit_union_type(self, typ: UnionType) -> None:
        self._out.write('Union[')
        self.write_list(typ.items)
        self._out.write(']')

    def visit_type_type(self, typ: TypeType) -> None:
        self._out.write('type[')
        typ.item.accept(self)
        self._out.write(']')


def type_str(typ: Type) -> str:
    out = io.StringIO()
    typ.accept(TypeStrVisitor(out))
    return out.getvalue()


def type_info_str(info: TypeInfo) -> str:
    return info._fullname
