from omcore.text.docwrap.api import docwrap
from omcore.text.docwrap.rendering import render


_DOCUMENT = """\
Rebuilding the index

Workers produce a new index in the background while readers continue using the previous generation.
Only publish a generation once every shard has reported its checksum.

- Prepare the input directory and collect the manifest.
  - Keep a snapshot of the previous generation so readers can finish.
  - Retry missing segments before starting the merge.
- Merge the segments in sequence.
  Keep the original order when the scores agree.

    build-index --verify --publish

The manifest and diagnostics are kept alongside the new generation.
"""


def work(n: int) -> list[str]:
    return [render(docwrap(_DOCUMENT, width=38 + (i % 4) * 9)) for i in range(n)]
