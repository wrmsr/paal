import enum
import typing as ta

from ..enum import Enum


##


def test_the_enum_hashes_in_c_and_is_an_enum() -> None:
    class Kind(Enum):
        A = 1
        B = 2

    assert isinstance(Kind.A, enum.Enum)
    hasher: ta.Any = Kind.__hash__
    assert hasher is object.__hash__
    assert {Kind.A: 'a', Kind.B: 'b'}[Kind.B] == 'b'
    assert Kind(1) is Kind.A and Kind['B'] is Kind.B and list(Kind) == [Kind.A, Kind.B]
    assert Kind.A == Kind.A and Kind.A != Kind.B
