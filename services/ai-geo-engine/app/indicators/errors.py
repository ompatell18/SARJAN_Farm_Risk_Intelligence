"""Indicator engine exceptions."""


class IndicatorError(Exception):
    """Base class for indicator engine errors."""


class GeometryValidationError(IndicatorError):
    """The parcel geometry is malformed, invalid or unrealistic."""

    def __init__(self, messages: list[str]) -> None:
        super().__init__("; ".join(messages))
        self.messages = messages


class IndicatorInputError(IndicatorError):
    """Supplied indicator input data is missing, inconsistent or out of range."""

    def __init__(self, messages: list[str]) -> None:
        super().__init__("; ".join(messages))
        self.messages = messages


class ProviderError(IndicatorError):
    """A data provider is misconfigured or its data failed an integrity check."""


class ParcelNotFoundError(IndicatorError):
    """No stored indicators and no provider record for the parcel."""
