"""Filter deployments, sort by latency and project nested fields through a compiled JMESPath expression."""
import typing as ta

from omcore.specs import jmespath


def make_work() -> ta.Callable[[int], list[ta.Any]]:
    query = jmespath.compile(
        'sort_by(services[?active && metrics.latency > `20`], &metrics.latency)'
        '[].{name: name, p95: metrics.latency, region: tags[0]}',
    )
    services = [
        {'name': f'api-{i}', 'active': bool(i % 3), 'metrics': {'latency': (i * 19) % 97}, 'tags': [f'zone-{i % 4}']}
        for i in range(48)
    ]

    def work(n: int) -> list[ta.Any]:
        return [query.search({'services': services}) for _ in range(n)]

    return work
