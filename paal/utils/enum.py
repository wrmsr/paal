import enum


##


class Enum(enum.Enum):
    """
    `enum.Enum`, hashed as any object is: by identity, in C. (`enum`'s own `__hash__` hashes the member's name, from
    Python; members are singletons compared by identity, so the hash of the object is as good.)
    """

    __hash__ = object.__hash__
