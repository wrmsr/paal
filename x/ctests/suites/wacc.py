"""Runner and discovery for Nora Sandler's Writing a C Compiler test suite (`ref/ctests/wacc`)."""
import json
import pathlib
import re
import typing as ta

from ..types import Case
from ..types import CaseKind
from ..types import DiscoverContext
from ..types import SkipCategory
from ..types import SkipReason
from .base import CTestSuite


##


_CHAPTER_RE = re.compile(r'^chapter_(\d+)/')
_MAIN_DEF_RE = re.compile(r'\bmain\s*\(')


def _is_x86_64(arch: str) -> bool:
    return arch.lower() in ('amd64', 'x86_64')


def _asm_suffix(host_os: str) -> str:
    return '_osx.s' if host_os == 'darwin' else '_linux.s'


def _chapter_20_needs_wrapper(
        src: pathlib.Path,
        assembly_libs: ta.Sequence[str],
) -> bool:
    if any(lib.endswith('_wrapper') for lib in assembly_libs):
        return False

    return _MAIN_DEF_RE.search(src.read_text(encoding='utf-8')) is None


class WaccSuite(CTestSuite):
    name = 'wacc'
    description = 'Writing a C Compiler test suite (chapters 1-20 positive & ABI tests)'
    default_rel_root = 'ref/ctests/wacc'

    def validate_root(self, root: pathlib.Path) -> None:
        super().validate_root(root)
        if not (root / 'expected_results.json').is_file() or not (root / 'test_properties.json').is_file():
            raise ValueError(f'Not a valid wacc checkout: {root}')

    def discover(
            self,
            root: pathlib.Path,
            ctx: DiscoverContext,
    ) -> ta.Iterator[Case]:
        self.validate_root(root)

        tests_dir = root / 'tests'
        expected: dict[str, dict[str, ta.Any]] = json.loads((root / 'expected_results.json').read_bytes())
        props: dict[str, ta.Any] = json.loads((root / 'test_properties.json').read_bytes())

        min_ch, max_ch = ctx.wacc_chapters
        is_x86 = _is_x86_64(ctx.host_arch)
        asm_sfx = _asm_suffix(ctx.host_os)
        ch20_wrapper = tests_dir / 'chapter_20' / 'helper_libs' / f'wrapper{asm_sfx}'

        libs_map: dict[str, list[str]] = props.get('libs', {})
        asm_map: dict[str, list[str]] = props.get('assembly_libs', {})
        math_set: frozenset[str] = frozenset(props.get('requires_mathlib', ()))

        for key, want in sorted(expected.items()):
            match = _CHAPTER_RE.match(key)
            if match is None:
                continue

            chapter = int(match.group(1))
            if not (min_ch <= chapter <= max_ch):
                continue

            # Chapters 1-18 put positive tests under `chapter_N/valid/`; chapters 19-20 contain only positive tests.
            if chapter <= 18 and not key.startswith(f'chapter_{chapter}/valid/'):
                continue

            src = tests_dir / key
            helpers: list[pathlib.Path] = [tests_dir / rel for rel in libs_map.get(key, ())]
            asm_libs = asm_map.get(key, ())
            has_asm = bool(asm_libs)
            helpers.extend(tests_dir / (rel + asm_sfx) for rel in asm_libs)

            if chapter == 20 and _chapter_20_needs_wrapper(src, asm_libs):
                helpers.append(ch20_wrapper)
                has_asm = True

            skip: SkipReason | None = None
            if has_asm and not is_x86:
                skip = SkipReason(SkipCategory.PLATFORM, 'requires x86-64 assembly helper')

            # Exchange library and client roles to test both directions of the native ABI boundary.
            if 'libraries' in pathlib.Path(key).parts:
                client = src.with_name(src.stem + '_client.c')
                pairs: list[tuple[pathlib.Path, list[pathlib.Path]]] = [
                    (src, [client, *helpers]),
                    (client, [src, *helpers]),
                ]
            else:
                pairs = [(src, helpers)]

            want_rc = int(want['return_code'])
            want_stdout = str(want.get('stdout', '')).encode('utf-8')
            link_math = key in math_set and ctx.host_os != 'darwin'

            for source, other in pairs:
                yield Case(
                    suite=self.name,
                    name=source.relative_to(tests_dir).as_posix(),
                    source=source,
                    kind=CaseKind.RUN,
                    expected_status=want_rc,
                    expected_stdout=want_stdout,
                    require_empty_stderr=True,
                    helpers=tuple(other),
                    link_math=link_math,
                    skip=skip,
                )


def _main() -> None:
    from ..cli import run_cli

    raise SystemExit(run_cli(default_suites=('wacc',)))


if __name__ == '__main__':
    _main()
