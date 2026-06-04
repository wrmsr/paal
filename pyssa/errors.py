class PyssaError(Exception):
    pass


class UnsupportedPythonVersionError(PyssaError):
    pass


class BytecodeDecodeError(PyssaError):
    pass


class ExceptionTableError(PyssaError):
    pass


class UnsupportedOpcodeError(PyssaError):
    pass


class CfgError(PyssaError):
    pass


class VerificationError(PyssaError):
    pass


class LoweringError(PyssaError):
    pass


class QbeError(PyssaError):
    pass
