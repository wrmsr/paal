import logging

from ..json import JsonLoggingFormatter


##


def test_json_logs():
    for f in [
        JsonLoggingFormatter(),
    ]:
        handler = logging.StreamHandler()
        handler.setFormatter(f)

        log = logging.getLogger(__name__)
        log.handlers.clear()
        log.handlers.append(handler)
        log.setLevel(logging.INFO)

        print()
        log.info('hi')
        log.warning('hi')
        log.error('hi')
