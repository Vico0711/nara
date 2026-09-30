class MemoryError(Exception):
    """Error base de la memoria persistente."""


class MemoryNotFoundError(MemoryError):
    """La memoria solicitada no existe."""


class MemoryInactiveError(MemoryError):
    """La memoria está desactivada."""


class MemoryAlreadyActiveError(MemoryError):
    """La memoria ya se encuentra activa."""


class MemoryExpiredError(MemoryError):
    """La memoria alcanzó su fecha de expiración."""