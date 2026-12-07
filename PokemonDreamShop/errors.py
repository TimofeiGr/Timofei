"""Expected business errors exposed to the presentation layer."""


class ValidationError(ValueError):
    pass


class StockError(ValidationError):
    pass


class PriceChanged(ValidationError):
    pass


class StorageError(RuntimeError):
    pass
