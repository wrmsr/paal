"""
Update `.gitattributes` `linguist-generated` entries for all `@paal-generated` files discovered via `paal.tools.magic`.

Re-implements omdev's `update-generated` workflow courteously (preserves existing `.gitattributes` content outside the
managed marker block and skips writing when unchanged to preserve file mtime).
"""
import os.path
import typing as ta

from ..utils import check
from ..utils.pygen import WriteStatus
from .magic import C_MAGIC_STYLE
from .magic import PY_MAGIC_STYLE
from .magic import MagicStyle
from .magic import find_magic_files


##


GENERATED_KEY = '@paal-generated'
BEGIN_MARKER = f'#### begin {GENERATED_KEY} ####'
END_MARKER = f'#### end {GENERATED_KEY} ####'

DEFAULT_STYLES: tuple[MagicStyle, ...] = (
    PY_MAGIC_STYLE,
    C_MAGIC_STYLE,
)


DEFAULT_EXTRA_ROOT_FILES: tuple[str, ...] = (
    '.manifests.json',
)


def find_generated_files(
        src_roots: ta.Sequence[str],
        *,
        styles: ta.Sequence[MagicStyle] = DEFAULT_STYLES,
        key: str = GENERATED_KEY,
        extra_root_files: ta.Sequence[str] = DEFAULT_EXTRA_ROOT_FILES,
) -> list[str]:
    gen_files: set[str] = set()
    for style in styles:
        for fp in find_magic_files(style, src_roots, keys=[key]):
            gen_files.add(fp.replace(os.sep, '/'))
    for root in src_roots:
        for extra in extra_root_files:
            ep = os.path.normpath(os.path.join(root, extra))
            if os.path.isfile(ep):
                gen_files.add(ep.replace(os.sep, '/'))
    return sorted(gen_files)


def render_gitattributes(
        existing_src: str | None,
        gen_files: ta.Sequence[str],
) -> str:
    sorted_files = sorted(set(gen_files))
    gen_lines: list[str] = [
        BEGIN_MARKER,
        '',
        *(
            [
                *[f'{fp} linguist-generated' for fp in sorted_files],
                '',
            ]
            if sorted_files
            else []
        ),
        END_MARKER,
    ]

    if existing_src is None:
        out_lines = gen_lines
    else:
        in_lines = existing_src.splitlines()
        begin_positions = [i for i, line in enumerate(in_lines) if line == BEGIN_MARKER]
        end_positions = [i for i, line in enumerate(in_lines) if line == END_MARKER]

        if not begin_positions:
            check.empty(end_positions)
            if in_lines:
                out_lines = [
                    *in_lines,
                    *([] if not in_lines[-1] else ['']),
                    *gen_lines,
                ]
            else:
                out_lines = gen_lines
        else:
            begin_pos = check.single(begin_positions)
            end_pos = check.single(end_positions)
            check.state(begin_pos < end_pos)
            out_lines = [
                *in_lines[:begin_pos],
                *gen_lines,
                *in_lines[end_pos + 1:],
            ]

    return '\n'.join([
        *out_lines,
        *([''] if not out_lines or out_lines[-1] else []),
    ])


def update_gitattributes(
        src_roots: ta.Sequence[str],
        *,
        gitattributes_path: str = '.gitattributes',
        styles: ta.Sequence[MagicStyle] = DEFAULT_STYLES,
        check_git_dir: bool = True,
        dry_run: bool = False,
) -> tuple[WriteStatus, list[str]]:
    if check_git_dir:
        check.state(os.path.isdir('.git'), 'Must run from a git repository root containing .git/')

    gen_files = find_generated_files(src_roots, styles=styles)

    existing_src: str | None = None
    if os.path.isfile(gitattributes_path):
        with open(gitattributes_path, encoding='utf-8') as f:
            existing_src = f.read()

    rendered = render_gitattributes(existing_src, gen_files)

    if existing_src is not None:
        if existing_src == rendered:
            return ('unchanged', gen_files)
        status: WriteStatus = 'updated'
    else:
        status = 'created'

    if not dry_run:
        with open(gitattributes_path, 'w', encoding='utf-8') as f:
            f.write(rendered)

    return (status, gen_files)


##


def _main(argv: ta.Sequence[str] | None = None) -> int:
    import argparse  # noqa: PLC0415

    parser = argparse.ArgumentParser(prog='python -m paal.tools.gitgenerated')
    parser.add_argument('roots', nargs='*', help='Source root directories to scan (default: paal).')
    parser.add_argument('--file', dest='gitattributes_path', default='.gitattributes')
    parser.add_argument('--dry-run', action='store_true')

    ns = parser.parse_args(argv)
    roots = ns.roots or ['paal']
    status, gen_files = update_gitattributes(
        roots,
        gitattributes_path=ns.gitattributes_path,
        dry_run=ns.dry_run,
    )
    print(f'[{status}] {ns.gitattributes_path} ({len(gen_files)} generated files)')
    return 0


if __name__ == '__main__':
    raise SystemExit(_main())
