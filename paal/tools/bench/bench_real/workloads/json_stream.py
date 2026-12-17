import json
import typing as ta

from omcore.formats.json import stream


def make_work() -> ta.Callable[[int], list[str]]:
    docs = [
        json.dumps({'orders': [
            {
                'id': i + k,
                'customer': f'c{i}',
                'items': [{'sku': f'x{j}', 'qty': j, 'price': j * 1.5, 'tags': ['t', 'u']} for j in range(4)],
                'notes': None,
                'ok': True,
            }
            for i in range(6)
        ]})
        for k in range(3)
    ]

    def work(n: int) -> list[str]:
        out = []
        for i in range(n):
            v = stream.stream_parse_one_value(docs[i % len(docs)])
            out.append(stream.StreamJsonRenderer.render_str(stream.yield_events(v)))
        return out

    return work
