"""Runner and discovery for MIR's MIT-licensed `lacc` C test suite (`ref/ctests/mir/c-tests/lacc`)."""
import pathlib
import typing as ta

from ..types import Case
from ..types import CaseKind
from ..types import DiscoverContext
from ..types import SkipCategory
from ..types import SkipReason
from .base import CTestSuite
from .base import SkipRule
from .base import resolve_skip


##


_LONG_DOUBLE_CASES: frozenset[str] = frozenset({
    'ldouble-load-direct.c',
    'long-double-arithmetic.c',
    'long-double-compare.c',
    'long-double-function.c',
    'long-double-load.c',
    'long-double-struct.c',
    'long-double-union.c',
})

_STATIC_SKIP_RULES: ta.Mapping[str, SkipRule] = frozendict({
    'comment.c': SkipRule(
        SkipCategory.KNOWN_GAP,
        'requires C11 phase-1 trigraph translation (??= -> #); unsupported by paal.tools.c',
    ),
    'declaration-default-int.c': SkipRule(
        SkipCategory.INVALID_TEST,
        'C89 implicit int (static baz = 42; bar(a, b)); invalid in ISO C11',
        applies_to_cc_only=True,
    ),
    'compound-assignment-basic.c': SkipRule(
        SkipCategory.INVALID_TEST,
        'unsequenced modification UB (c -= c += d; -Wsequence-point)',
        applies_to_cc_only=True,
    ),
})


class LaccSuite(CTestSuite):
    name = 'lacc'
    description = "MIR's lacc C compiler regression suite (c-tests/lacc)"
    default_rel_root = 'ref/ctests/mir'

    def _lacc_dir(self, root: pathlib.Path) -> pathlib.Path:
        if (root / 'c-tests' / 'lacc').is_dir():
            return root / 'c-tests' / 'lacc'
        return root

    def validate_root(self, root: pathlib.Path) -> None:
        super().validate_root(root)
        lacc_dir = self._lacc_dir(root)
        if not lacc_dir.is_dir() or not (lacc_dir / 'LICENSE.md').is_file():
            raise ValueError(f'Not a valid MIR / lacc checkout: {root}')

    def discover(
            self,
            root: pathlib.Path,
            ctx: DiscoverContext,
    ) -> ta.Iterator[Case]:
        self.validate_root(root)
        lacc_dir = self._lacc_dir(root)
        need_16b_ldbl_skip = not ctx.cc_only and ctx.target.long_double_size != 8

        for path in sorted(lacc_dir.glob('*.c')):
            rc_path = path.with_suffix('.c.expectrc')
            expected_rc = int(rc_path.read_text(encoding='utf-8').strip()) if rc_path.is_file() else 0

            skip: SkipReason | None = None
            if path.name in _LONG_DOUBLE_CASES and need_16b_ldbl_skip:
                skip = resolve_skip(
                    SkipRule(
                        SkipCategory.KNOWN_GAP,
                        f'16-byte long double unsupported on target {ctx.target.name!r}',
                    ),
                    ctx,
                )
            else:
                skip = resolve_skip(_STATIC_SKIP_RULES.get(path.name), ctx)

            yield Case(
                suite=self.name,
                name=path.name,
                source=path,
                kind=CaseKind.RUN,
                expected_status=expected_rc,
                skip=skip,
            )


def _main() -> None:
    from ..cli import run_cli

    raise SystemExit(run_cli(default_suites=('lacc',)))


if __name__ == '__main__':
    _main()
