import typing as ta

from ... import check
from ... import dataclasses as dc
from ... import reflect as rfl
from ..api.contexts import MarshalContext
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.specs import Spec
from ..api.types import Marshaler
from ..api.types import MarshalerFactory
from ..api.types import Unmarshaler
from ..api.types import UnmarshalerFactory
from ..api.values import Value


##


def get_literal_types(rty: rfl.Type) -> list[rfl.LiteralType] | None:
    lits: ta.Sequence[rfl.Type]
    if isinstance(rty, rfl.LiteralType):
        lits = (rty,)
    elif isinstance(rty, rfl.UnionType) and all(isinstance(it, rfl.LiteralType) for it in rty.items):
        lits = rty.items
    else:
        return None

    ret: list[rfl.LiteralType] = []
    for lit in lits:
        lit = check.isinstance(lit, rfl.LiteralType)
        if lit.fallback.type.is_enum:
            return None
        ret.append(lit)
    return ret


def _single_literal_value_type(lits: ta.Sequence[rfl.LiteralType]) -> type | None:
    v_tys = {type(lit.value) for lit in lits}
    if len(v_tys) != 1:
        return None
    return check.single(v_tys)


def _check_literal_in(v: ta.Any, typed_vs: frozenset[tuple[type, ta.Any]]) -> ta.Any:
    if (type(v), v) not in typed_vs:
        raise ValueError(f'Value {v!r} not in allowed literals {[val for _, val in typed_vs]!r}')
    return v


@ta.final
@dc.dataclass(frozen=True, slots=True)
class LiteralMarshaler(Marshaler):
    e: Marshaler
    vs: frozenset[tuple[type, ta.Any]]

    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return self.e.marshal(ctx, _check_literal_in(o, self.vs))


@ta.final
class LiteralMarshalerFactory(MarshalerFactory):
    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (lits := get_literal_types(spec)) is None or (ety := _single_literal_value_type(lits)) is None:
            return None
        typed_vs = frozenset((type(lit.value), lit.value) for lit in lits)
        return lambda: LiteralMarshaler(ctx.make_marshaler(ety), typed_vs)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class LiteralUnmarshaler(Unmarshaler):
    e: Unmarshaler
    vs: frozenset[tuple[type, ta.Any]]

    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return _check_literal_in(self.e.unmarshal(ctx, v), self.vs)


@ta.final
class LiteralUnmarshalerFactory(UnmarshalerFactory):
    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if not isinstance(spec, rfl.Type):
            return None
        if (lits := get_literal_types(spec)) is None or (ety := _single_literal_value_type(lits)) is None:
            return None
        typed_vs = frozenset((type(lit.value), lit.value) for lit in lits)
        return lambda: LiteralUnmarshaler(ctx.make_unmarshaler(ety), typed_vs)
