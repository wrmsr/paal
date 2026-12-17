"""Use the standard grammar interpreter to parse structured access-log records."""
import typing as ta

from omcore.text.abnf.meta import parse_grammar
from omcore.text.abnf.utils import only_match_rules


_GRAMMAR = """
    record = method SP route SP status SP duration *(SP field)
    method = "GET" / "POST" / "DELETE"
    route = 1*("/" 1*(ALPHA / DIGIT / "-"))
    status = 3DIGIT
    duration = 1*DIGIT "ms"
    field = 1*ALPHA "=" 1*(ALPHA / DIGIT / "-")
"""


def make_work() -> ta.Callable[[int], list[list[str]]]:
    grammar = parse_grammar(_GRAMMAR, root='record')
    records = (
        'GET /api/builds/273 200 37ms host=worker-4 cache=hit',
        'POST /api/queue 202 149ms host=worker-2 user=kim',
        'DELETE /api/builds/98/artifacts 404 8ms host=worker-3',
    )

    def work(n: int) -> list[list[str]]:
        out = []
        for i in range(n):
            record = records[i % len(records)]
            match = grammar.parse(record, complete=True)
            if match is None:
                raise ValueError(record)
            out.append([record[m.start:m.end] for m in only_match_rules(match).children])
        return out

    return work
