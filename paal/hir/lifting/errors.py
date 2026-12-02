##


class HirUnsupportedError(Exception):
    """A function this engine does not compile (yet): another engine's, or the interpreter's."""

    def __init__(self, reason: str, detail: str = '', *, site: int | None = None) -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)

        self.reason = reason
        self.detail = detail

        # the one instruction (its bytecode offset) whose typed form cannot be made, where that is all that is
        # wrong: the function compiles with that instruction lifted as itself
        self.site = site
