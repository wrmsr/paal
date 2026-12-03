"""Encode numeric, alphanumeric and URL payloads and serialize their module matrices for a terminal."""
import io

from omdev.qr.encoding import make
from omdev.qr.writers import write_terminal_compact


_PAYLOADS = (
    '0123456789' * 12,
    'STATION 24: PACKAGE A-912 / BIN 37',
    'https://example.org/track?shipment=2771&destination=warehouse-west&service=standard',
)


def work(n: int) -> list[str]:
    out = []
    for i in range(n):
        code = make(_PAYLOADS[i % len(_PAYLOADS)])
        buf = io.StringIO()
        write_terminal_compact(code.matrix, code.matrix_size, buf)
        out.append(buf.getvalue())
    return out
