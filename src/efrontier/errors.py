"""Exception hierarchy. Every error raised on purpose by efrontier derives from EfrontierError."""

from __future__ import annotations


class EfrontierError(Exception):
    """Base class for all efrontier errors."""


class InputError(EfrontierError, ValueError):
    """Invalid user input: configuration, asset references, constraints or matrices."""


class InfeasibleError(EfrontierError):
    """The constraints admit no portfolio."""


class OptimisationError(EfrontierError):
    """A solver failed to return a usable solution."""


class DataUnavailableError(EfrontierError):
    """A market-data source returned no usable data for a symbol."""


class UnknownAssetError(EfrontierError):
    """An asset reference is not in the registry and could not be resolved."""


class LLMError(EfrontierError):
    """The LLM provider returned an error or an unusable response."""


class ResolutionError(EfrontierError):
    """The asset-resolution agent could not produce a validated asset."""


class UnconfirmedAssetError(EfrontierError):
    """An LLM proposal for a new asset needs confirmation before it can be used."""

    def __init__(self, message: str, proposal: object | None = None):
        super().__init__(message)
        self.proposal = proposal
