import os
import typing as ta

from ...utils import dataclasses as dc
from ...utils.cached import cached_function


##


class DirWalkCache:
    @dc.dataclass(frozen=True)
    class Entry:
        root: str
        dirs: ta.Sequence[str]
        files: ta.Sequence[str]

    @cached_function
    def list_dir(self, path: str) -> ta.Sequence[Entry]:
        return [
            self.Entry(root, list(dirs), list(files))
            for root, dirs, files in os.walk(path)
        ]
