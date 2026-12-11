class DataGenError(Exception):
    """Base class for data-generation errors."""


class ExportError(DataGenError):
    """Generated records could not be turned into Sheet rows."""
