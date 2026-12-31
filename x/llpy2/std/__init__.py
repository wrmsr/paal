"""
Zero-GC, compile-time-generic, ownership- & region-checked standard library for `x.llpy2`.

Usable across all three targets: `paal/_rt`, `paal/llpy` JIT helpers, and standalone native binaries.
"""
from .arena import Arena
from .hashmap import HashMap
from .io import File
from .option import Option
from .result import Result
from .slice import Slice
from .str import Str
from .str import StrBuf
from .sync import OsThread
from .sync import SpinGuard
from .sync import SpinMutex
from .vec import Vec
