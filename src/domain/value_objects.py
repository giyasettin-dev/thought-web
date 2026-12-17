"""Immutable Value Objects for the ThoughtWeb domain."""

from __future__ import annotations

import math
import re
import uuid
from dataclasses import dataclass
from datetime import datetime

from .exceptions import DomainError

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

DEFAULT_PALETTE: tuple[str, ...] = (
    "#7aa2f7",  # soft periwinkle
    "#9ece6a",  # sage green
    "#bb9af7",  # lavender
    "#e0af68",  # warm amber
    "#7dcfff",  # sky cyan
    "#f7768e",  # coral rose
    "#73daca",  # seafoam
    "#ff9e64",  # peach
)


@dataclass(frozen=True)
class ThoughtId:
    """Unique identifier for a Thought entity."""

    value: str

    def __post_init__(self) -> None:
        if not self.value or not self.value.strip():
            raise DomainError("ThoughtId cannot be empty.")

    @classmethod
    def generate(cls) -> ThoughtId:
        return cls(uuid.uuid4().hex[:12])

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class Position:
    """2D world-space coordinate on the infinite canvas."""

    x: float
    y: float

    def translate(self, dx: float, dy: float) -> Position:
        return Position(self.x + dx, self.y + dy)

    def distance_to(self, other: Position) -> float:
        return math.hypot(self.x - other.x, self.y - other.y)


@dataclass(frozen=True)
class ThoughtTitle:
    """Validated short label for a Thought."""

    value: str
    MAX_LENGTH = 200

    def __post_init__(self) -> None:
        cleaned = self.value.strip()
        if not cleaned:
            cleaned = "Untitled"
        if len(cleaned) > self.MAX_LENGTH:
            cleaned = cleaned[: self.MAX_LENGTH]
        object.__setattr__(self, "value", cleaned)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class BranchColor:
    """Validated hex color for visual branch grouping."""

    hex: str

    def __post_init__(self) -> None:
        normalized = self.hex.strip().lower()
        if not _HEX_COLOR_RE.match(normalized):
            raise DomainError(f"Invalid hex color: '{self.hex}'. Expected #RRGGBB.")
        object.__setattr__(self, "hex", normalized)

    @classmethod
    def default(cls) -> BranchColor:
        return cls(DEFAULT_PALETTE[0])

    @classmethod
    def for_index(cls, index: int) -> BranchColor:
        return cls(DEFAULT_PALETTE[index % len(DEFAULT_PALETTE)])


@dataclass(frozen=True)
class NodeSize:
    """Relative visual size multiplier for a Thought (applied on top of depth scale)."""

    multiplier: float = 1.0
    MIN_MULTIPLIER = 0.5
    MAX_MULTIPLIER = 2.5

    def __post_init__(self) -> None:
        clamped = round(
            max(self.MIN_MULTIPLIER, min(self.MAX_MULTIPLIER, float(self.multiplier))),
            2,
        )
        object.__setattr__(self, "multiplier", clamped)

    @classmethod
    def default(cls) -> NodeSize:
        return cls(1.0)


@dataclass(frozen=True)
class ThoughtStatus:
    """Explicit lifecycle flag: either 'ongoing' or 'finished'."""

    value: str = "ongoing"
    VALID_VALUES: tuple[str, ...] = ("ongoing", "finished")

    def __post_init__(self) -> None:
        normalized = self.value.strip().lower()
        if normalized not in self.VALID_VALUES:
            raise DomainError(
                f"Invalid status '{self.value}'. Expected 'ongoing' or 'finished'."
            )
        object.__setattr__(self, "value", normalized)

    @classmethod
    def ongoing(cls) -> ThoughtStatus:
        return cls("ongoing")

    @classmethod
    def finished(cls) -> ThoughtStatus:
        return cls("finished")

    @property
    def is_finished(self) -> bool:
        return self.value == "finished"


@dataclass(frozen=True)
class Deadline:
    """Local ISO-8601 target expiration datetime (YYYY-MM-DDTHH:MM)."""

    iso: str

    def __post_init__(self) -> None:
        cleaned = self.iso.strip()
        try:
            parsed = datetime.fromisoformat(cleaned)
        except ValueError as exc:
            raise DomainError(f"Invalid deadline format: '{self.iso}'.") from exc
        # Normalize to minute precision local ISO string (YYYY-MM-DDTHH:MM)
        object.__setattr__(self, "iso", parsed.strftime("%Y-%m-%dT%H:%M"))

    def as_datetime(self) -> datetime:
        return datetime.fromisoformat(self.iso)
