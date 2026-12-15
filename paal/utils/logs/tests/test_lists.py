import asyncio
import logging

from ..infos import LoggingContextInfos
from ..lists import ListAsyncLogger
from ..lists import ListLogger


##


def test_logs_lists():
    log = ListLogger(level=logging.INFO)
    log.info('hi')
    [e] = log.entries
    assert e.must_get_info(LoggingContextInfos.Caller).func_name == 'test_logs_lists'


def test_async_logs_lists():
    async def inner():
        alog = ListAsyncLogger(level=logging.INFO)
        await alog.info('hi')
        [e] = alog.entries
        assert e.must_get_info(LoggingContextInfos.Caller).func_name == 'inner'

    asyncio.run(inner())
