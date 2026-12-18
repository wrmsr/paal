import typing as ta


##


class MarshalError(Exception):
    pass


class UnhandledTypeError(MarshalError, TypeError):
    def __init__(self, obj: ta.Any) -> None:
        super().__init__(obj)

        self.obj = obj


class ForbiddenError(MarshalError, TypeError):
    pass


class ForbiddenTypeError(ForbiddenError):
    def __init__(self, obj: ta.Any) -> None:
        super().__init__(obj)

        self.obj = obj


class ConfigRegistrySealedError(MarshalError):
    pass
