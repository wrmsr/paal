#!/usr/bin/env python3
"""
TODO:
 - https://github.com/mtkennerly/dunamai
"""
import argparse
import re
import string


##


_ROOT_PKG = (__package__ or '').partition('.')[0]

_PY_VERSION_PAT = re.compile(r"^(?P<prefix>__version__\s*=\s*(?P<q>['\"]))(?P<version>[^'\"]+)(?P=q)(?P<suffix>\s*)$")
_TOML_VERSION_PAT = re.compile(r"^(?P<prefix>version\s*=\s*(?P<q>['\"]))(?P<version>[^'\"]+)(?P=q)(?P<suffix>\s*)$")
_TOML_DEP_PAT = re.compile(rf'(?P<prefix>{re.escape(_ROOT_PKG)}(?:-autoload)?==)(?P<version>[0-9A-Za-z._-]+)')


def bump_version_str(version: str) -> str:
    parts = version.split('.')
    rp = parts[-1]
    try:
        n = int(rp)
    except ValueError:
        ni = [i for i in range(len(rp)) if rp[i] not in string.digits][-1] + 1
        tp, np = rp[:ni], rp[ni:]
        n = int(np)
    else:
        tp = ''
    return '.'.join([*parts[:-1], tp + str(n + 1)])


def bump_source(src: str, *, path: str) -> str:
    is_toml = path.endswith('.toml')
    lines = src.splitlines(keepends=True)
    for i, l in enumerate(lines):
        eol = '\r\n' if l.endswith('\r\n') else ('\n' if l.endswith('\n') else '')
        body = l[:-len(eol)] if eol else l
        pat = _TOML_VERSION_PAT if is_toml else _PY_VERSION_PAT
        if (m := pat.fullmatch(body)) is not None:
            nv = bump_version_str(m.group('version'))
            lines[i] = f"{m.group('prefix')}{nv}{m.group('q')}{m.group('suffix')}{eol}"
        elif is_toml and _ROOT_PKG and _TOML_DEP_PAT.search(body):
            lines[i] = _TOML_DEP_PAT.sub(
                lambda dm: f"{dm.group('prefix')}{bump_version_str(dm.group('version'))}",
                body,
            ) + eol
    return ''.join(lines)


def _main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument('files', nargs='+')
    parser.add_argument('-w', '--write', action='store_true')
    args = parser.parse_args()

    for path in args.files:
        with open(path) as f:
            src = f.read()

        new_src = bump_source(src, path=path)

        if args.write:
            with open(path, 'w') as f:
                f.write(new_src)
        else:
            print(new_src)


if __name__ == '__main__':
    _main()
