"""Data models and custom exceptions for Shelf Control."""

from dataclasses import dataclass

@dataclass
class Material:
    """A material type tracked in stock."""

    id: int
    name: str
    unit: str
    # The type allows None; the default uses None when no description is given.
    description: str | None = None


class MaterialNotFoundError(Exception):
    """Raised when a requested material does not exist."""
    pass