"""
Deterministic, courteous `_dataclasses.py` emitter built on `paal.utils.pygen`.

Deduplicates installers by compiled source, orders entries stably by `(cls_module, cls_qualname)` for minimal git diffs,
preserves file mtime when unchanged, and removes stale generated files when empty.
"""
import dataclasses as dc
import hashlib
import os.path
import typing as ta

from ...check import check
from ...pygen import PREGEN_HEADER_LINES
from ...pygen import PyWriter
from ...pygen import WriteStatus
from ...pygen import remove_generated_file
from ...pygen import string_literal_lines
from ...pygen import write_generated_file
from .dumping import DumpedDataclass
from .dumping import DumperOutput


##


DEFAULT_TARGET_LINE_WIDTH = 120


@dc.dataclass(frozen=True, kw_only=True)
class EmitResult:
    pkg_name: str
    out_path: str
    status: WriteStatus
    num_classes: int
    num_installers: int
    import_errors: ta.Mapping[str, str]


##


def _emit_registry_boilerplate(w: PyWriter, impl_key: str) -> None:
    for line in PREGEN_HEADER_LINES:
        w.line(line)
    w.blanks(2)
    w.line('##')
    w.blanks(2)
    w.line('REGISTRY_BY_SPEC_KEY = {}')
    w.line('REGISTRY_BY_CLS_NAME = {}')
    w.blanks(2)
    with w.def_('_register', ('**kwargs',)):
        with w.def_('inner', ('fn',)):
            with w.block("for key in kwargs['spec_keys']:"):
                with w.block('if key in REGISTRY_BY_SPEC_KEY:'):
                    w.line("raise RuntimeError('Conflicting dataclass cache key')")
                w.line('REGISTRY_BY_SPEC_KEY[key] = (kwargs, fn)')
            w.line("REGISTRY_BY_CLS_NAME.update({cn: (kwargs, fn) for cn in kwargs['cls_names']})")
            w.line('return fn')
        w.line('return inner')
    w.blanks(2)
    w.line('##')
    w.blanks(2)
    w.line(f'IMPLEMENTATION_KEY = {impl_key!r}')


def render_dataclasses_module(
        output: DumperOutput,
        *,
        target_line_width: int = DEFAULT_TARGET_LINE_WIDTH,
) -> tuple[str | None, int, int]:
    """
    Render `_dataclasses.py` source from `output`.

    Returns `(source_or_none, num_classes, num_installers)`. Returns `None` when there are zero cacheable dataclasses.
    """

    processed_modules = set(output.processed_modules)
    dumped_by_source: dict[
        tuple[str, str | None, tuple[str, ...]],
        list[DumpedDataclass],
    ] = {}
    seen_cls_names: set[tuple[str, str]] = set()

    for x in output.dumped:
        if x.cls_module not in processed_modules or x.spec_key is None:
            continue

        cls_name = (x.cls_module, x.cls_qualname)
        check.not_in(
            cls_name,
            seen_cls_names,
            f'Class {cls_name!r} was dumped twice - check for duplicate imports or failed module reloads.',
        )
        seen_cls_names.add(cls_name)

        src_key = (x.pre_fn_name, x.post_fn_name, x.fn_lines)
        if (lst := dumped_by_source.get(src_key)) is None:
            dumped_by_source[src_key] = [x]
        else:
            if set(x.refs) != set(lst[0].refs):
                raise RuntimeError(f'Mismatched refs for identical installer source: {x!r} != {lst[0]!r}')
            lst.append(x)

    if not dumped_by_source:
        return (None, 0, 0)

    w = PyWriter()
    _emit_registry_boilerplate(w, output.implementation_key)

    # Order groups by lexicographically smallest `(cls_module, cls_qualname)` for minimal git diffs.
    groups = sorted(
        dumped_by_source.values(),
        key=lambda grp: min((y.cls_module, y.cls_qualname) for y in grp),
    )

    for grp in groups:
        x = grp[0]
        installer_sha1 = hashlib.sha1(  # noqa: S324
            repr((x.pre_fn_name, x.post_fn_name, x.fn_lines)).encode('utf-8'),
        ).hexdigest()
        factory_name = f'{x.pre_fn_name}__{installer_sha1}'

        w.blanks(2)
        with w.parens('@_register(', ')'):
            w.line(f'installer_sha1={installer_sha1!r},')
            with w.parens('spec_keys=(', '),'):
                for key in sorted({check.not_none(y.spec_key) for y in grp}):
                    for line in string_literal_lines(key, indent=0, width=target_line_width - 8, suffix=','):
                        w.line(line)
            with w.parens('cls_names=(', '),'):
                for cn in sorted((y.cls_module, y.cls_qualname) for y in grp):
                    single = f'{cn!r},'
                    if len(single) + 8 <= target_line_width:
                        w.line(single)
                    else:
                        with w.parens('(', '),'):
                            for line in string_literal_lines(cn[0], indent=0, width=target_line_width - 12, suffix=','):
                                w.line(line)
                            for line in string_literal_lines(cn[1], indent=0, width=target_line_width - 12, suffix=','):
                                w.line(line)

        with w.def_(factory_name):
            w.embed(x.fn_lines)
            w.blank()
            if x.post_fn_name is not None:
                w.line(f'return ({x.pre_fn_name}, {x.post_fn_name})')
            else:
                w.line(f'return {x.pre_fn_name}')

    return (w.render() + '\n', len(seen_cls_names), len(groups))


def emit_dataclasses_file(
        output: DumperOutput,
        *,
        dry_run: bool = False,
        print_code: bool = False,
        target_line_width: int = DEFAULT_TARGET_LINE_WIDTH,
) -> EmitResult:
    out_path = os.path.join(os.path.dirname(output.init_file_path), '_dataclasses.py')

    code, num_classes, num_installers = render_dataclasses_module(
        output,
        target_line_width=target_line_width,
    )

    if print_code and code is not None:
        print(code)

    if code is None:
        status = remove_generated_file(out_path, dry_run=dry_run)
    else:
        status = write_generated_file(out_path, code, dry_run=dry_run)

    return EmitResult(
        pkg_name=output.pkg_name,
        out_path=out_path,
        status=status,
        num_classes=num_classes,
        num_installers=num_installers,
        import_errors=output.import_errors,
    )
