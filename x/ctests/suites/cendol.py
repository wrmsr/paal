"""Runner and discovery for the Cendol ISO C11 test suite (`ref/ctests/cendol`)."""
import pathlib
import re
import typing as ta

from ..types import Case
from ..types import CaseKind
from ..types import DiscoverContext
from ..types import SkipCategory
from .base import CTestSuite
from .base import SkipRule
from .base import resolve_skip


##


_HEADER_FIELD_RE = re.compile(r'^// (STANDARD|EXPECT|CATEGORY):[ \t]*(\w+)', re.MULTILINE)

_STANDARD_SKIP_RULES: ta.Mapping[str, SkipRule] = frozendict({
    '00009_pos_complex_arith.c': SkipRule(
        SkipCategory.KNOWN_GAP,
        '_Complex and imaginary literals unsupported (__STDC_NO_COMPLEX__=1)',
    ),
    '00018_pos_generic_decay_and_qualifier_stripping.c': SkipRule(
        SkipCategory.INVALID_TEST,
        'invalid C11: expects _Generic association type T (int[4]) to decay to int *',
        applies_to_cc_only=True,
    ),
    '00035_pos_vla_sizeof_side_effect.c': SkipRule(
        SkipCategory.KNOWN_GAP,
        'sizeof on VLA type name with side effects unsupported (__STDC_NO_VLA__=1)',
    ),
    '00098_pos_vla_multi_dim.c': SkipRule(
        SkipCategory.KNOWN_GAP,
        'multi-dimensional runtime VLAs unsupported (__STDC_NO_VLA__=1)',
    ),
    '00104_pos_vla_prototype.c': SkipRule(
        SkipCategory.KNOWN_GAP,
        'VLA function prototype parameters unsupported (__STDC_NO_VLA__=1)',
    ),
    '00110_pos_vla_typedef.c': SkipRule(
        SkipCategory.KNOWN_GAP,
        'VLA typedefs unsupported (__STDC_NO_VLA__=1)',
    ),
})

_PP_SKIP_RULES: ta.Mapping[str, SkipRule] = frozendict({})


def _parse_header_fields(path: pathlib.Path) -> dict[str, str]:
    header = path.read_text(encoding='utf-8')[:1024]
    return dict(_HEADER_FIELD_RE.findall(header))


class CendolSuite(CTestSuite):
    name = 'cendol'
    description = 'Cendol ISO C11 standard positive and preprocessor test suite'
    default_rel_root = 'ref/ctests/cendol'

    def validate_root(self, root: pathlib.Path) -> None:
        super().validate_root(root)
        if not (root / 'tests' / 'standard').is_dir() or not (root / 'runner' / 'engine.py').is_file():
            raise ValueError(f'Not a valid cendol checkout: {root}')

    def discover(
            self,
            root: pathlib.Path,
            ctx: DiscoverContext,
    ) -> ta.Iterator[Case]:
        self.validate_root(root)

        std_dir = root / 'tests' / 'standard'
        for path in sorted(std_dir.glob('*.c')):
            fields = _parse_header_fields(path)
            if fields.get('STANDARD') != 'C11':
                continue

            mode = fields.get('EXPECT')
            if mode not in ('run_success', 'compile_success'):
                continue

            yield Case(
                suite=self.name,
                name=f'standard/{path.name}',
                source=path,
                kind=CaseKind.RUN if mode == 'run_success' else CaseKind.COMPILE,
                expected_status=0,
                skip=resolve_skip(_STANDARD_SKIP_RULES.get(path.name), ctx),
            )

        if not ctx.include_cendol_pp:
            return

        pp_dir = root / 'tests' / 'pp'
        if not pp_dir.is_dir():
            return

        for path in sorted(pp_dir.glob('*.c')):
            fields = _parse_header_fields(path)
            if fields.get('STANDARD') != 'C11':
                continue

            expect_fail = fields.get('EXPECT') == 'fail'
            expected_file = path.with_name(path.name + '.expected')

            yield Case(
                suite=self.name,
                name=f'pp/{path.name}',
                source=path,
                kind=CaseKind.PREPROCESS,
                include_dirs=(root,),
                expect_error=expect_fail,
                expected_pp_path=expected_file if expected_file.is_file() else None,
                skip=resolve_skip(_PP_SKIP_RULES.get(path.name), ctx),
            )


def _main() -> None:
    from ..cli import run_cli

    raise SystemExit(run_cli(default_suites=('cendol',)))


if __name__ == '__main__':
    _main()
