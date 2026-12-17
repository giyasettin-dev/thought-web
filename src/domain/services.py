"""Pure Domain Services for spatial placement and AI-ready context assembly."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from .value_objects import Position, ThoughtId

if TYPE_CHECKING:
    from .entities import Thought
    from .thought_web import ThoughtWeb


class SpatialLayoutService:
    """Computes semantic scale and organic auto-placement for nested thoughts."""

    SCALE_DECAY = 0.58
    ROOT_BASE_RADIUS = 44.0
    ROOT_ORBIT_DISTANCE = 220.0

    @classmethod
    def depth_scale(cls, depth: int) -> float:
        """Semantic scale multiplier for a given nesting depth."""
        return cls.SCALE_DECAY ** max(0, depth)

    @classmethod
    def node_radius(cls, depth: int) -> float:
        """World-space node radius for a given nesting depth."""
        return cls.ROOT_BASE_RADIUS * cls.depth_scale(depth)

    @classmethod
    def compute_child_position(
        cls,
        parent_pos: Position,
        parent_depth: int,
        existing_sibling_positions: list[Position],
        grandparent_pos: Position | None = None,
    ) -> Position:
        """Place a newly sprouted child cleanly around its parent.

        If the parent has a grandparent, prefer fanning outward away from it;
        otherwise spread evenly around the full circle using a golden-angle offset.
        """
        distance = cls.ROOT_ORBIT_DISTANCE * cls.depth_scale(parent_depth)
        index = len(existing_sibling_positions)

        if grandparent_pos is not None:
            outward_angle = math.atan2(
                parent_pos.y - grandparent_pos.y,
                parent_pos.x - grandparent_pos.x,
            )
            # Alternate left/right in an organic fan outward from the parent
            step = 0.52  # ~30 degrees
            if index == 0:
                angle = outward_angle
            else:
                ring = (index + 1) // 2
                sign = 1 if index % 2 == 1 else -1
                angle = outward_angle + sign * ring * step
        else:
            # Spread around the root cleanly using golden angle for natural balance
            golden_angle = 2.399963229728653  # ~137.5 degrees
            angle = -math.pi / 4 + index * golden_angle

        # Gently nudge radius outward if many siblings share the same ring
        ring_boost = 1.0 + 0.08 * (index // 6)
        r = distance * ring_boost
        return Position(
            x=round(parent_pos.x + math.cos(angle) * r, 2),
            y=round(parent_pos.y + math.sin(angle) * r, 2),
        )


@dataclass(frozen=True)
class ThoughtContext:
    """Structured hierarchy & neighborhood context for a single thought.

    Designed for both UI breadcrumbs and future AI 'expand this detail' prompts.
    """

    thought: Thought
    ancestors: tuple[Thought, ...]  # ordered from root -> immediate parent
    siblings: tuple[Thought, ...]
    children: tuple[Thought, ...]
    cross_linked: tuple[Thought, ...]

    def breadcrumb_titles(self) -> list[str]:
        return [a.title.value for a in self.ancestors] + [self.thought.title.value]


@dataclass(frozen=True)
class SuggestedThought:
    """A single candidate child thought proposed by an AI advisor."""

    title: str
    note: str = ""


@dataclass(frozen=True)
class ExpansionResult:
    """Structured advice and candidate sub-thoughts for expanding a Thought."""

    advice: str
    suggestions: tuple[SuggestedThought, ...]
    provider: str
    model: str


@dataclass(frozen=True)
class DeadlineAlert:
    """A due milestone notification for an ongoing Thought with a deadline."""

    thought_id: ThoughtId
    thought_title: str
    deadline_iso: str
    milestone_key: str
    milestone_label: str
    covered_milestones: tuple[str, ...]


class DeadlineNotificationService:
    """Evaluates 1w / 24h / 12h / 6h deadline milestones for ongoing thoughts."""

    # Ordered from coarsest to most urgent
    MILESTONES: tuple[tuple[str, int, str], ...] = (
        ("1w", 7 * 24 * 3600, "1 week left"),
        ("24h", 24 * 3600, "24 hours left"),
        ("12h", 12 * 3600, "12 hours left"),
        ("6h", 6 * 3600, "6 hours left"),
    )

    @classmethod
    def evaluate_due_alerts(
        cls, web: ThoughtWeb, now: datetime
    ) -> list[DeadlineAlert]:
        """Return at most one (most urgent) un-notified alert per ongoing thought."""
        alerts: list[DeadlineAlert] = []
        for thought in web.all_thoughts():
            if thought.status.is_finished or thought.deadline is None:
                continue

            remaining_seconds = (thought.deadline.as_datetime() - now).total_seconds()
            if remaining_seconds <= 0:
                continue

            crossed = [
                (key, label)
                for key, threshold_sec, label in cls.MILESTONES
                if remaining_seconds <= threshold_sec
            ]
            if not crossed:
                continue

            most_urgent_key, most_urgent_label = crossed[-1]
            if most_urgent_key in thought.notified_milestones:
                continue

            covered = tuple(key for key, _ in crossed)
            alerts.append(
                DeadlineAlert(
                    thought_id=thought.id,
                    thought_title=thought.title.value,
                    deadline_iso=thought.deadline.iso,
                    milestone_key=most_urgent_key,
                    milestone_label=most_urgent_label,
                    covered_milestones=covered,
                )
            )
        return alerts


class ThoughtContextBuilder:
    """Builds a rich ThoughtContext snapshot from a ThoughtWeb aggregate."""

    @staticmethod
    def build(web: ThoughtWeb, thought_id: ThoughtId) -> ThoughtContext:
        thought = web.get_thought(thought_id)
        ancestors = tuple(web.ancestors_of(thought_id))
        children = tuple(web.children_of(thought_id))

        if thought.parent_id is not None:
            siblings = tuple(
                t for t in web.children_of(thought.parent_id) if t.id != thought_id
            )
        else:
            siblings = tuple(t for t in web.roots() if t.id != thought_id)

        cross_linked_ids = web.cross_linked_ids_of(thought_id)
        cross_linked = tuple(web.get_thought(cid) for cid in cross_linked_ids)

        return ThoughtContext(
            thought=thought,
            ancestors=ancestors,
            siblings=siblings,
            children=children,
            cross_linked=cross_linked,
        )
