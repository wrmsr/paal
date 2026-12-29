"""Re-export facade and unified registration for sequence MIR intrinsics (`bytes_`, `tuples`, `lists`, `arrays`)."""
import typing as ta

from . import arrays
from . import bytes_
from . import lists
from . import tuples
from .bytes_ import bytearray_item_inline  # noqa: F401
from .bytes_ import bytearray_store_inline  # noqa: F401
from .bytes_ import bytes_item_inline  # noqa: F401
from .bytes_ import bytes_slice_to_int_inline  # noqa: F401
from .bytes_ import bytes_to_int_inline  # noqa: F401
from .bytes_ import str_item_fast_inline  # noqa: F401
from .bytes_ import str_ord_item_inline  # noqa: F401
from .lists import list_append_local_inline  # noqa: F401
from .lists import list_append_unique_inline  # noqa: F401
from .lists import list_item_fast_inline  # noqa: F401
from .lists import list_store_local_inline  # noqa: F401
from .lists import list_store_unique_inline  # noqa: F401
from .tuples import tuple_item_inline  # noqa: F401


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Registration


def register(reg: StubRegistry) -> None:
    bytes_.register(reg)
    tuples.register(reg)
    lists.register(reg)
    arrays.register(reg)
