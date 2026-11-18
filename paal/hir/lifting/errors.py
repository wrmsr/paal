##


class HirUnsupportedError(Exception):
    """A function this engine does not compile (yet): another engine's, or the interpreter's."""

    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)

        self.reason = reason
        self.detail = detail
