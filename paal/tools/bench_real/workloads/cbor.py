"""Round-trip batches of heterogeneous telemetry through the pure-Python CBOR codec."""
import typing as ta

from omcore.formats.cbor.py import all as cbor


def make_work() -> ta.Callable[[int], list[tuple[bytes, ta.Any]]]:
    batch = {
        'station': 'delta',
        'calibration': bytes(range(128)),
        'samples': [
            {'at': 1_800_000_000 + i, 'id': i, 'values': [i * 0.25, -i, i > 12, None], 'raw': bytes([i]) * 9}
            for i in range(48)
        ],
    }

    def work(n: int) -> list[tuple[bytes, ta.Any]]:
        out = []
        for _ in range(n):
            encoded = cbor.dumps(batch)
            out.append((encoded, cbor.loads(encoded)))
        return out

    return work
