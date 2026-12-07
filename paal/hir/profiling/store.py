"""
The words a code object's probes record into.

One store per code object, made with its first compile and kept with every compile after it (the compiled code's
metadata holds it: the words live as long as any code that writes them). A probe's words for an instruction are
handed out the first time they are asked for and stay where they are - their address is in machine code - so a
later compile that records the same thing goes on where the earlier one stopped, and one that records something
new simply asks for more.

Backed by the non-GC C++ `_rt.ProfileStore` (C `calloc` word chunks + open-addressed C index under `PyMutex`) so
probe allocations from ephemeral `paal-scratch` threads never allocate Python `int`/`bytearray`/`dict` objects into
scratch mimalloc segments and add zero Python GC-tracked objects.
"""
import typing as ta

from ... import _rt


##


class Words(ta.NamedTuple):
    addr: int
    n: int


ProfileStore = _rt.ProfileStore


def new_profile_store() -> ProfileStore:
    return ProfileStore()


def recycle_profile_store(store: ProfileStore) -> None:
    pass
