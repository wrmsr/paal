import json
import urllib.request

from ..utils import argparse as ap
from ..utils import check


##


DEFAULT_PYPI_URL = 'https://pypi.org/'


def lookup_latest_package_version(
        package: str,
        *,
        pypi_url: str = DEFAULT_PYPI_URL,
) -> str:
    pkg_name = check.non_empty_str(package)
    with urllib.request.urlopen(f'{pypi_url.rstrip("/")}/pypi/{pkg_name}/json') as resp:  # noqa
        buf = resp.read()
    # https://github.com/python/cpython/blob/51d4bf1e0e5349090da72721c865b6c2b28277f3/Tools/scripts/checkpip.py
    dct = json.loads(buf.decode('utf-8'))
    return check.non_empty_str(dct['info']['version'])


##


class Cli(ap.Cli):
    @ap.cmd(
        ap.arg('package'),
    )
    def lookup_latest_version(self) -> None:
        print(lookup_latest_package_version(self.args.package))


if __name__ == '__main__':
    Cli()()
