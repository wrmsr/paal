"""Decode a service manifest with aliases, merge keys, flow collections and a block scalar."""
import typing as ta

from omcore.formats.yaml.goyaml.decoding import yaml_decode


_MANIFEST = """\
defaults: &defaults
  retries: 3
  ports: [8080, 8081]
  labels: {team: infra, state: ready}
services:
"""


def make_work() -> ta.Callable[[int], list[ta.Any]]:
    manifest = _MANIFEST + ''.join(
        f'  shard-{i}:\n    <<: *defaults\n    replicas: {i + 1}\n'
        f'    address: https://node-{i}.example.org\n    script: |\n      check\n      start shard-{i}\n'
        for i in range(12)
    )

    def work(n: int) -> list[ta.Any]:
        return [yaml_decode(manifest) for _ in range(n)]

    return work
