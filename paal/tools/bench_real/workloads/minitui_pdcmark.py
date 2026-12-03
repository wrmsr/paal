"""Incremental Markdown parsing up to settled MdBlocks, including the final pending tail."""
import random
import typing as ta

from omdev.minitui.text.markdown.backends import get_markdown_stream
from omdev.minitui.text.markdown.base import MdBlock


_SECTION = """\
## Build {i}

Run **tests** with `check`. See [the report](https://example.org/report/{i}).

- fetch inputs
  - verify the checksum
- compile and test

> Release *only* after review.

| target | result |
|:-------|-------:|
| arm64  | {i} |

```python
print({i})
```

"""


def _chunks(size: int) -> list[str]:
    sections: list[str] = []
    length = 0
    while length < size:
        section = _SECTION.format(i=len(sections))
        sections.append(section)
        length += len(section)
    text = ''.join(sections)[:size]
    rng = random.Random(32)
    chunks = []
    pos = 0
    while pos < len(text):
        end = pos + rng.randint(19, 221)
        chunks.append(text[pos:end])
        pos = end
    return chunks


def make_work() -> ta.Callable[[int], list[list[MdBlock]]]:
    chunks = _chunks(32 * 1024)

    def work(n: int) -> list[list[MdBlock]]:
        docs = []
        for _ in range(n):
            backend = get_markdown_stream('pdcmark')
            blocks = []
            for chunk in chunks:
                backend.feed(chunk)
                blocks.extend(backend.pop_settled())
            blocks.extend(backend.finalize())
            docs.append(blocks)
        return docs

    return work
