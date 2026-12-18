class ReflectionError(Exception):
    pass


##


class ReflectionTypeError(ReflectionError, TypeError):
    pass


class UnsupportedTypeOperationError(ReflectionTypeError):
    pass


class UnreflectableTypeError(ReflectionTypeError):
    pass


class RecursiveTypeReflectionError(ReflectionTypeError):
    pass


##


class ReflectionValueError(ReflectionError, ValueError):
    pass


##


class ReflectionRuntimeError(ReflectionError, RuntimeError):
    pass


class FrozenMirrorReflectionError(ReflectionRuntimeError):
    pass
