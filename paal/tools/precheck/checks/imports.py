import dataclasses as dc
import os.path
import typing as ta

from ....utils.srccaches import HeadersCache
from ...imports import ImportAnalyzer
from ..base import Precheck
from ..base import PrecheckContext
from ..caches import DirWalkCache


##


def _has_bare_noqa(line: str | None) -> bool:
    return bool(line and line.rstrip().endswith('# noqa'))


def _is_ruff_noqa_file(headers_cache: HeadersCache, py_file: str) -> bool:
    if isinstance(header_lines := headers_cache.get_file_headers(py_file), Exception):
        return True
    return any(hl.src.strip() == '# ruff: noqa' for hl in header_lines)


def _iter_py_files(dir_walk_cache: DirWalkCache, src_root: str) -> ta.Sequence[str]:
    return sorted(
        os.path.join(e.root, f)
        for e in dir_walk_cache.list_dir(src_root)
        for f in e.files
        if f.endswith('.py')
    )


##


class RootRelativeImportPrecheck(Precheck['RootRelativeImportPrecheck.Config']):
    @dc.dataclass(frozen=True)
    class Config(Precheck.Config):
        pass

    def __init__(
            self,
            context: PrecheckContext,
            config: Config = Config(),
            *,
            dir_walk_cache: DirWalkCache,
            headers_cache: HeadersCache,
            import_analyzer: ImportAnalyzer,
    ) -> None:
        super().__init__(config)

        self._context = context

        self._dir_walk_cache = dir_walk_cache
        self._headers_cache = headers_cache
        self._import_analyzer = import_analyzer

    async def _run_py_file(self, py_file: str, root_pkg: str) -> ta.AsyncGenerator[Precheck.Violation]:
        if _is_ruff_noqa_file(self._headers_cache, py_file):
            return

        for imp in self._import_analyzer.get_file_imports(py_file):
            if _has_bare_noqa(imp.line):
                continue

            if imp.level == 0 and imp.root_package == root_pkg:
                yield Precheck.Violation(
                    self,
                    f'Root relative import in file {py_file}:{imp.lineno}: {imp.target_module!r}',
                )

    async def _run_src_root(self, src_root: str) -> ta.AsyncGenerator[Precheck.Violation]:
        root_pkg = os.path.basename(os.path.normpath(src_root))

        for py_file in _iter_py_files(self._dir_walk_cache, src_root):
            async for v in self._run_py_file(py_file, root_pkg):
                yield v

    async def run(self) -> ta.AsyncGenerator[Precheck.Violation]:
        for src_root in sorted(self._context.src_roots):
            async for v in self._run_src_root(src_root):
                yield v


##


class TransitiveImportPrecheck(Precheck['TransitiveImportPrecheck.Config']):
    @dc.dataclass(frozen=True)
    class Config(Precheck.Config):
        pass

    def __init__(
            self,
            context: PrecheckContext,
            config: Config = Config(),
            *,
            dir_walk_cache: DirWalkCache,
            headers_cache: HeadersCache,
            import_analyzer: ImportAnalyzer,
    ) -> None:
        super().__init__(config)

        self._context = context

        self._dir_walk_cache = dir_walk_cache
        self._headers_cache = headers_cache
        self._import_analyzer = import_analyzer

    async def _run_py_file(self, py_file: str) -> ta.AsyncGenerator[Precheck.Violation]:
        if _is_ruff_noqa_file(self._headers_cache, py_file):
            return

        for res in self._import_analyzer.analyze_file(py_file):
            if _has_bare_noqa(res.imp.line):
                continue

            if res.is_transitive and not res.chain[0].is_package:
                chain_str = ' -> '.join(hop.format() for hop in res.chain)
                yield Precheck.Violation(
                    self,
                    f'Transitive import in file {py_file}:{res.imp.lineno}: {chain_str}',
                )

    async def _run_src_root(self, src_root: str) -> ta.AsyncGenerator[Precheck.Violation]:
        for py_file in _iter_py_files(self._dir_walk_cache, src_root):
            async for v in self._run_py_file(py_file):
                yield v

    async def run(self) -> ta.AsyncGenerator[Precheck.Violation]:
        for src_root in sorted(self._context.src_roots):
            async for v in self._run_src_root(src_root):
                yield v
