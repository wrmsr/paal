"""Runner and discovery for Andrew Chambers' C compiler test suite (`ref/ctests/chambers`)."""
import pathlib
import typing as ta

from ..types import Case
from ..types import CaseKind
from ..types import DiscoverContext
from .base import CTestSuite


##


_POSITIVE_DIRS: tuple[str, ...] = (
    'execute',
    'bugs',
    'cpp',
)


class ChambersSuite(CTestSuite):
    name = 'chambers'
    description = "Andrew Chambers' C compiler positive execute, bugs, and cpp tests"
    default_rel_root = 'ref/ctests/chambers'

    def validate_root(self, root: pathlib.Path) -> None:
        super().validate_root(root)
        if not (root / 'test' / 'execute').is_dir() or not (root / 'test' / 'LICENSE').is_file():
            raise ValueError(f'Not a valid chambers checkout: {root}')

    def discover(
            self,
            root: pathlib.Path,
            ctx: DiscoverContext,
    ) -> ta.Iterator[Case]:
        self.validate_root(root)

        # Positive execute, regression, and preprocessor programs expecting exit status 0.
        # Chambers' `test/error` and `test/cpperror` suites are omitted because several cases assert
        # rejections specific to `6c` (including valid C11 such as partially initialized arrays).
        test_dir = root / 'test'
        for folder in _POSITIVE_DIRS:
            for path in sorted((test_dir / folder).glob('*.c')):
                yield Case(
                    suite=self.name,
                    name=f'{folder}/{path.name}',
                    source=path,
                    kind=CaseKind.RUN,
                    expected_status=0,
                )


def _main() -> None:
    from ..cli import run_cli

    raise SystemExit(run_cli(default_suites=('chambers',)))


if __name__ == '__main__':
    _main()
