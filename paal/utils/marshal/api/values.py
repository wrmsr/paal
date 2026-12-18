import typing as ta


##


type Value = (
    None |
    bool |
    int |
    float |
    str |
    bytes |
    bytearray |
    ta.Sequence[Value] |
    ta.Mapping[ta.Any, Value]
)
