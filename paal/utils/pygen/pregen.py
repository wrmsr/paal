"""Shared pregen generated-file conventions, safe-overwrite checks, and courteous file writers."""
import os
import os.path
import typing as ta


##


GENERATED_MARKER = '# @paal-generated'

PREGEN_HEADER_LINES: tuple[str, ...] = (
    GENERATED_MARKER,
    '# type: ignore',
    '# ruff: noqa',
    '# flake8: noqa',
)

WriteStatus: ta.TypeAlias = ta.Literal['created', 'updated', 'unchanged', 'deleted', 'absent']


def is_generated_source(src: str) -> bool:
    """Return True if leading header comments contain `GENERATED_MARKER`."""

    for line in src.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if not stripped.startswith('#'):
            return False
        if stripped == GENERATED_MARKER:
            return True
    return False


def is_generated_py_file(file_path: str) -> bool:
    with open(file_path, encoding='utf-8') as f:
        return is_generated_source(f.read())


def write_generated_file(
        file_path: str,
        content: str,
        *,
        dry_run: bool = False,
) -> WriteStatus:
    """
    Courteously write a generated Python file.

    Refuses to overwrite an existing file lacking `GENERATED_MARKER`, and skips writing (preserving mtime) when content
    is unchanged.
    """

    if os.path.isfile(file_path):
        with open(file_path, encoding='utf-8') as f:
            existing = f.read()
        if not is_generated_source(existing):
            raise RuntimeError(f'Refusing to overwrite non-generated file: {file_path!r}')
        if existing == content:
            return 'unchanged'
        if not dry_run:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
        return 'updated'

    if not dry_run:
        parent = os.path.dirname(file_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(content)
    return 'created'


def remove_generated_file(
        file_path: str,
        *,
        dry_run: bool = False,
) -> WriteStatus:
    """Delete an obsolete generated Python file after verifying it carries `GENERATED_MARKER`."""

    if not os.path.isfile(file_path):
        return 'absent'
    if not is_generated_py_file(file_path):
        raise RuntimeError(f'Refusing to remove non-generated file: {file_path!r}')
    if not dry_run:
        os.remove(file_path)
    return 'deleted'
