"""Domain Entities for ThoughtWeb."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from .value_objects import (
    BranchColor,
    Deadline,
    NodeSize,
    Position,
    ThoughtId,
    ThoughtStatus,
    ThoughtTitle,
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Thought:
    """A single node in the ThoughtWeb, nestable to arbitrary depth."""

    id: ThoughtId
    title: ThoughtTitle
    position: Position
    parent_id: ThoughtId | None = None
    note: str = ""
    color: BranchColor | None = None
    size: NodeSize = field(default_factory=NodeSize.default)
    status: ThoughtStatus = field(default_factory=ThoughtStatus.ongoing)
    deadline: Deadline | None = None
    notified_milestones: tuple[str, ...] = ()
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def rename(self, new_title: ThoughtTitle) -> None:
        self.title = new_title
        self.updated_at = utc_now_iso()

    def update_note(self, new_note: str) -> None:
        self.note = new_note
        self.updated_at = utc_now_iso()

    def set_color(self, color: BranchColor | None) -> None:
        self.color = color
        self.updated_at = utc_now_iso()

    def resize(self, size: NodeSize) -> None:
        self.size = size
        self.updated_at = utc_now_iso()

    def set_status(self, status: ThoughtStatus) -> None:
        self.status = status
        self.updated_at = utc_now_iso()

    def set_deadline(self, deadline: Deadline | None) -> None:
        if self.deadline != deadline:
            self.deadline = deadline
            # Changing or clearing a deadline resets milestone delivery history
            self.notified_milestones = ()
            self.updated_at = utc_now_iso()

    def mark_milestones_notified(self, milestone_keys: tuple[str, ...]) -> None:
        merged = tuple(dict.fromkeys((*self.notified_milestones, *milestone_keys)))
        self.notified_milestones = merged

    def move_by(self, dx: float, dy: float) -> None:
        self.position = self.position.translate(dx, dy)
        self.updated_at = utc_now_iso()

    def move_to(self, position: Position) -> None:
        self.position = position
        self.updated_at = utc_now_iso()


@dataclass(frozen=True)
class CrossLink:
    """An undirected web link connecting two thoughts across branches."""

    source_id: ThoughtId
    target_id: ThoughtId
    label: str = ""
    created_at: str = field(default_factory=utc_now_iso)

    def connects(self, a: ThoughtId, b: ThoughtId) -> bool:
        return (self.source_id == a and self.target_id == b) or (
            self.source_id == b and self.target_id == a
        )

    def touches(self, thought_id: ThoughtId) -> bool:
        return self.source_id == thought_id or self.target_id == thought_id

    def other_end(self, thought_id: ThoughtId) -> ThoughtId | None:
        if self.source_id == thought_id:
            return self.target_id
        if self.target_id == thought_id:
            return self.source_id
        return None
