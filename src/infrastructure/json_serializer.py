"""JSON serializer/deserializer for the ThoughtWeb aggregate."""

from __future__ import annotations

from typing import Any

from src.domain import (
    BranchColor,
    CrossLink,
    Deadline,
    NodeSize,
    Position,
    Thought,
    ThoughtId,
    ThoughtStatus,
    ThoughtTitle,
    ThoughtWeb,
)


class JsonThoughtWebSerializer:
    SCHEMA_VERSION = 1

    @classmethod
    def to_dict(cls, web: ThoughtWeb) -> dict[str, Any]:
        return {
            "schemaVersion": cls.SCHEMA_VERSION,
            "thoughts": [
                {
                    "id": str(t.id),
                    "parentId": str(t.parent_id) if t.parent_id else None,
                    "title": t.title.value,
                    "note": t.note,
                    "position": {"x": t.position.x, "y": t.position.y},
                    "color": t.color.hex if t.color else None,
                    "size": t.size.multiplier,
                    "status": t.status.value,
                    "deadline": t.deadline.iso if t.deadline else None,
                    "notifiedMilestones": list(t.notified_milestones),
                    "createdAt": t.created_at,
                    "updatedAt": t.updated_at,
                }
                for t in web.all_thoughts()
            ],
            "crossLinks": [
                {
                    "sourceId": str(link.source_id),
                    "targetId": str(link.target_id),
                    "label": link.label,
                    "createdAt": link.created_at,
                }
                for link in web.all_cross_links()
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> ThoughtWeb:
        thoughts: list[Thought] = []
        for raw in payload.get("thoughts", []):
            pos = raw.get("position", {})
            thoughts.append(
                Thought(
                    id=ThoughtId(raw["id"]),
                    parent_id=(
                        ThoughtId(raw["parentId"]) if raw.get("parentId") else None
                    ),
                    title=ThoughtTitle(raw.get("title", "Untitled")),
                    note=raw.get("note", ""),
                    position=Position(
                        float(pos.get("x", 0.0)),
                        float(pos.get("y", 0.0)),
                    ),
                    color=(
                        BranchColor(raw["color"]) if raw.get("color") else None
                    ),
                    size=NodeSize(float(raw.get("size", 1.0))),
                    status=ThoughtStatus(str(raw.get("status") or "ongoing")),
                    deadline=(
                        Deadline(str(raw["deadline"])) if raw.get("deadline") else None
                    ),
                    notified_milestones=tuple(
                        str(m) for m in raw.get("notifiedMilestones", [])
                    ),
                    created_at=raw.get("createdAt", ""),
                    updated_at=raw.get("updatedAt", ""),
                )
            )

        cross_links: list[CrossLink] = []
        for raw_link in payload.get("crossLinks", []):
            cross_links.append(
                CrossLink(
                    source_id=ThoughtId(raw_link["sourceId"]),
                    target_id=ThoughtId(raw_link["targetId"]),
                    label=raw_link.get("label", ""),
                    created_at=raw_link.get("createdAt", ""),
                )
            )

        return ThoughtWeb(thoughts=thoughts, cross_links=cross_links)
