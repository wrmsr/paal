import typing as ta

from ..api.types import MarshalerFactory
from ..api.types import UnmarshalerFactory
from ..composite.aliases import TypeAliasMarshalerFactory
from ..composite.aliases import TypeAliasUnmarshalerFactory
from ..composite.iterables import IterableMarshalerFactory
from ..composite.iterables import IterableUnmarshalerFactory
from ..composite.literals import LiteralMarshalerFactory
from ..composite.literals import LiteralUnmarshalerFactory
from ..composite.mappings import MappingMarshalerFactory
from ..composite.mappings import MappingUnmarshalerFactory
from ..composite.maybes import MaybeMarshalerFactory
from ..composite.maybes import MaybeUnmarshalerFactory
from ..composite.newtypes import NewtypeMarshalerFactory
from ..composite.newtypes import NewtypeUnmarshalerFactory
from ..composite.optionals import OptionalMarshalerFactory
from ..composite.optionals import OptionalUnmarshalerFactory
from ..composite.tuples import TupleMarshalerFactory
from ..composite.tuples import TupleUnmarshalerFactory
from ..composite.unions.literals import LiteralUnionMarshalerFactory
from ..composite.unions.literals import LiteralUnionUnmarshalerFactory
from ..composite.unions.primitives import PrimitiveUnionMarshalerFactory
from ..composite.unions.primitives import PrimitiveUnionUnmarshalerFactory
from ..factories.vias import ViaConfigMarshalerFactory
from ..factories.vias import ViaConfigUnmarshalerFactory
from ..factories.vias import ViaMetadataMarshalerFactory
from ..factories.vias import ViaMetadataUnmarshalerFactory
from ..objects.dataclasses import DataclassFactory
from ..objects.marshal import ObjectMarshalerFactory
from ..objects.namedtuples import NamedtupleFactory
from ..objects.unmarshal import ObjectUnmarshalerFactory
from ..polymorphism.marshal import PolymorphismSpecMarshalerFactory
from ..polymorphism.metadata import PolymorphismMetadataFactory
from ..polymorphism.metadata import PolymorphismMetadataUnionFactory
from ..polymorphism.unmarshal import PolymorphismSpecUnmarshalerFactory
from ..singular.base64 import BYTES_MARSHALER_FACTORY
from ..singular.base64 import BYTES_UNMARSHALER_FACTORY
from ..singular.datetimes import DATETIME_MARSHALER_FACTORY
from ..singular.datetimes import DATETIME_UNMARSHALER_FACTORY
from ..singular.enums import EnumMarshalerFactory
from ..singular.enums import EnumUnmarshalerFactory
from ..singular.numbers import NUMBERS_MARSHALER_FACTORY
from ..singular.numbers import NUMBERS_UNMARSHALER_FACTORY
from ..singular.primitives import PRIMITIVE_MARSHALER_FACTORY
from ..singular.primitives import PRIMITIVE_UNMARSHALER_FACTORY
from ..singular.uuids import UUID_MARSHALER_FACTORY
from ..singular.uuids import UUID_UNMARSHALER_FACTORY
from ..trivial.any import ANY_MARSHALER_FACTORY
from ..trivial.any import ANY_UNMARSHALER_FACTORY


##


@ta.final
class DefaultStandardFactories(ta.NamedTuple):
    marshaler_factories: tuple[MarshalerFactory, ...]
    unmarshaler_factories: tuple[UnmarshalerFactory, ...]

    @classmethod
    def of_pairs(
            cls,
            pairs: ta.Sequence[tuple[MarshalerFactory | None, UnmarshalerFactory | None]],
    ) -> DefaultStandardFactories:
        return cls(
            tuple(mf for mf, _ in pairs if mf is not None),
            tuple(uf for _, uf in pairs if uf is not None),
        )


DEFAULT_STANDARD_FACTORIES: ta.Final = DefaultStandardFactories.of_pairs((
    (ViaConfigMarshalerFactory(), ViaConfigUnmarshalerFactory()),
    (ViaMetadataMarshalerFactory(), ViaMetadataUnmarshalerFactory()),
    (TypeAliasMarshalerFactory(), TypeAliasUnmarshalerFactory()),
    (PRIMITIVE_MARSHALER_FACTORY, PRIMITIVE_UNMARSHALER_FACTORY),
    (BYTES_MARSHALER_FACTORY, BYTES_UNMARSHALER_FACTORY),
    (NewtypeMarshalerFactory(), NewtypeUnmarshalerFactory()),
    (OptionalMarshalerFactory(), OptionalUnmarshalerFactory()),
    (LiteralUnionMarshalerFactory(), LiteralUnionUnmarshalerFactory()),
    (PrimitiveUnionMarshalerFactory(), PrimitiveUnionUnmarshalerFactory()),
    (PolymorphismMetadataFactory(), PolymorphismMetadataFactory()),
    (PolymorphismMetadataUnionFactory(), PolymorphismMetadataUnionFactory()),
    (PolymorphismSpecMarshalerFactory(), PolymorphismSpecUnmarshalerFactory()),
    (TupleMarshalerFactory(), TupleUnmarshalerFactory()),
    (ObjectMarshalerFactory(), ObjectUnmarshalerFactory()),
    (DataclassFactory(), DataclassFactory()),
    (NamedtupleFactory(), NamedtupleFactory()),
    (EnumMarshalerFactory(), EnumUnmarshalerFactory()),
    (LiteralMarshalerFactory(), LiteralUnmarshalerFactory()),
    (NUMBERS_MARSHALER_FACTORY, NUMBERS_UNMARSHALER_FACTORY),
    (UUID_MARSHALER_FACTORY, UUID_UNMARSHALER_FACTORY),
    (DATETIME_MARSHALER_FACTORY, DATETIME_UNMARSHALER_FACTORY),
    (MaybeMarshalerFactory(), MaybeUnmarshalerFactory()),
    (MappingMarshalerFactory(), MappingUnmarshalerFactory()),
    (IterableMarshalerFactory(), IterableUnmarshalerFactory()),
    (ANY_MARSHALER_FACTORY, ANY_UNMARSHALER_FACTORY),
))
