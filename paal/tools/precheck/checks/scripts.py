import dataclasses as dc
import os
import stat
import typing as ta

from ....utils.filecache import TextFileCache
from ... import magic
from ...imports import ImportAnalyzer
from ..base import Precheck
from ..base import PrecheckContext


##


def _has_bare_noqa(line: str | None) -> bool:
    return bool(line and line.rstrip().endswith('# noqa'))


class ScriptPrecheck(Precheck['ScriptPrecheck.Config']):
    @dc.dataclass(frozen=True)
    class Config(Precheck.Config):
        pass

    def __init__(
            self,
            context: PrecheckContext,
            config: Config = Config(),
            *,
            import_analyzer: ImportAnalyzer,
            text_file_cache: TextFileCache,
    ) -> None:
        super().__init__(config)

        self._context = context

        self._import_analyzer = import_analyzer
        self._text_file_cache = text_file_cache

    async def run(self) -> ta.AsyncGenerator[Precheck.Violation]:
        for fp in sorted(magic.find_magic_files(
                magic.PY_MAGIC_STYLE,
                self._context.src_roots,
                keys=['@paal-script'],
        )):
            if not (stat.S_IXUSR & os.stat(fp).st_mode):
                yield Precheck.Violation(self, f'script {fp} is not executable')

            src = self._text_file_cache.get_entry(fp).text()

            if not src.startswith('#!/usr/bin/env python3\n'):
                yield Precheck.Violation(self, f'script {fp} lacks correct shebang')

            imps = [
                imp
                for imp in self._import_analyzer.get_file_imports(fp)
                if not _has_bare_noqa(imp.line)
            ]

            deps = self._import_analyzer.get_import_deps(imps)
            if deps:
                yield Precheck.Violation(self, f'script {fp} has deps: {deps}')
