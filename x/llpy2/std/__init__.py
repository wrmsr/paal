"""
Zero-GC, compile-time-generic, ownership- & region-checked standard library for `x.llpy2`.

Usable across all three targets: `paal/_rt`, `paal/llpy` JIT helpers, and standalone native binaries.
"""
from .arena import (  # noqa: F401
    Arena,
)
from .hashmap import (  # noqa: F401
    HashMap,
)
from .io import (  # noqa: F401
    File,
    OsError,
)
from .option import (  # noqa: F401
    Option,
)
from .result import (  # noqa: F401
    Result,
)
from .slice import (  # noqa: F401
    Slice,
)
from .str import (  # noqa: F401
    Str,
    StrBuf,
)
from .sync import (  # noqa: F401
    OsThread,
    SpinGuard,
    SpinMutex,
)
from .vec import (  # noqa: F401
    Vec,
)
