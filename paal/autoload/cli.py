"""
CLI for installing or uninstalling the PEP 829 `paal_autoload.start` startup file in `site-packages`.

Usage:
    python -m paal.autoload install [--site-dir DIR]
    python -m paal.autoload uninstall [--site-dir DIR]
"""
import argparse
import os
import os.path
import sys
import sysconfig
import tempfile
import typing as ta
lazy import importlib.resources as _importlib_resources


##


_ROOT_PKG = __name__.partition('.')[0]

START_SRC_FILE_NAME = 'autoload.start'
START_DST_FILE_NAME = f'{_ROOT_PKG}_autoload.start'


def default_site_dir() -> str:
    path = sysconfig.get_path('purelib')
    if not path:
        raise RuntimeError('unable to determine site-packages directory from sysconfig purelib')
    return path


def read_start_bytes() -> bytes:
    pkg = __package__
    if not pkg:
        raise RuntimeError('unable to determine autoload package name')
    return _importlib_resources.files(pkg).joinpath(START_SRC_FILE_NAME).read_bytes()


def resolve_start_path(site_dir: str | None = None) -> str:
    target_dir = default_site_dir() if site_dir is None else site_dir
    return os.path.join(target_dir, START_DST_FILE_NAME)


def install_start_file(site_dir: str | None = None) -> tuple[str, bool]:
    target_dir = default_site_dir() if site_dir is None else site_dir
    if not os.path.isdir(target_dir):
        raise FileNotFoundError(f'site-packages directory does not exist: {target_dir}')

    dst = os.path.join(target_dir, START_DST_FILE_NAME)
    data = read_start_bytes()

    if not os.path.islink(dst) and os.path.isfile(dst):
        with open(dst, 'rb') as f:
            if f.read() == data:
                return (dst, False)

    fd, tmp_path = tempfile.mkstemp(prefix=f'.{START_DST_FILE_NAME}.', dir=target_dir)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, dst)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise

    return (dst, True)


def uninstall_start_file(site_dir: str | None = None) -> tuple[str, bool]:
    dst = resolve_start_path(site_dir)
    if not os.path.lexists(dst):
        return (dst, False)
    os.unlink(dst)
    return (dst, True)


def _cmd_install(args: argparse.Namespace) -> int:
    dst, changed = install_start_file(args.site_dir)
    if changed:
        print(f'installed {dst}')
    else:
        print(f'already installed: {dst}')
    return 0


def _cmd_uninstall(args: argparse.Namespace) -> int:
    dst, removed = uninstall_start_file(args.site_dir)
    if removed:
        print(f'uninstalled {dst}')
    else:
        print(f'not installed: {dst}')
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=f'python -m {_ROOT_PKG}.autoload',
        description=f'Install or uninstall {START_DST_FILE_NAME} in site-packages.',
    )
    sub = parser.add_subparsers(dest='command', required=True)

    p_install = sub.add_parser('install', help=f'install {START_DST_FILE_NAME} into site-packages')
    p_install.add_argument(
        '--site-dir',
        default=None,
        help='target site-packages directory (default: sysconfig purelib)',
    )
    p_install.set_defaults(func=_cmd_install)

    p_uninstall = sub.add_parser('uninstall', help=f'remove {START_DST_FILE_NAME} from site-packages')
    p_uninstall.add_argument(
        '--site-dir',
        default=None,
        help='target site-packages directory (default: sysconfig purelib)',
    )
    p_uninstall.set_defaults(func=_cmd_uninstall)

    return parser


def main(argv: ta.Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    return int(args.func(args))


def _main() -> None:
    raise SystemExit(main())


if __name__ == '__main__':
    _main()
