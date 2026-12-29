class QbeError(Exception):
    pass


class QbeCheckError(QbeError):
    pass


class QbeDieError(QbeError):
    pass


class QbeParseError(QbeError):
    pass
