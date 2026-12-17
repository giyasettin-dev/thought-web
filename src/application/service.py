"""Application Service coordinating ThoughtWeb use cases and persistence."""

from __future__ import annotations

from datetime import datetime
import threading
from typing import Any, Callable

from src.domain import (
    BranchColor,
    Deadline,
    DeadlineNotificationService,
    NodeSize,
    Position,
    SpatialLayoutService,
    Thought,
    ThoughtContextBuilder,
    ThoughtId,
    ThoughtStatus,
    ThoughtTitle,
    ThoughtWeb,
)
from .ports import Notifier, ThoughtExpansionAdvisor, ThoughtWebRepository


class ThoughtWebApplicationService:
    """Use-case facade for interacting with the ThoughtWeb aggregate."""

    MAX_UNDO_STEPS = 50

    def __init__(
        self,
        repository: ThoughtWebRepository,
        seed_factory: Callable[[], ThoughtWeb] | None = None,
    ) -> None:
        self._repository = repository
        self._seed_factory = seed_factory
        self._web: ThoughtWeb = self._repository.load()
        self._undo_stack: list[ThoughtWeb] = []
        self._redo_stack: list[ThoughtWeb] = []
        self._lock = threading.RLock()

    def reload(self) -> dict[str, Any]:
        self._web = self._repository.load()
        self._undo_stack.clear()
        self._redo_stack.clear()
        return self.get_snapshot()

    def get_snapshot(self) -> dict[str, Any]:
        return {
            "thoughts": [self._thought_to_dto(t) for t in self._web.all_thoughts()],
            "crossLinks": [
                {
                    "sourceId": str(link.source_id),
                    "targetId": str(link.target_id),
                    "label": link.label,
                    "createdAt": link.created_at,
                }
                for link in self._web.all_cross_links()
            ],
            "canUndo": len(self._undo_stack) > 0,
            "canRedo": len(self._redo_stack) > 0,
        }

    def undo(self) -> dict[str, Any]:
        if not self._undo_stack:
            return {"undone": False, "web": self.get_snapshot()}
        self._redo_stack.append(self._web.clone())
        self._web = self._undo_stack.pop()
        self._persist()
        return {"undone": True, "web": self.get_snapshot()}

    def redo(self) -> dict[str, Any]:
        if not self._redo_stack:
            return {"redone": False, "web": self.get_snapshot()}
        self._undo_stack.append(self._web.clone())
        self._web = self._redo_stack.pop()
        self._persist()
        return {"redone": True, "web": self.get_snapshot()}

    def reset_web(self, *, mode: str = "empty") -> dict[str, Any]:
        previous = self._web.clone()
        if mode == "seed" and self._seed_factory is not None:
            self._web = self._seed_factory()
        else:
            self._web = ThoughtWeb()
        self._commit_undo_point(previous)
        self._persist()
        return self.get_snapshot()

    def _commit_undo_point(self, previous_state: ThoughtWeb) -> None:
        self._undo_stack.append(previous_state)
        self._redo_stack.clear()
        if len(self._undo_stack) > self.MAX_UNDO_STEPS:
            self._undo_stack.pop(0)

    def create_root_thought(
        self,
        *,
        title: str,
        x: float,
        y: float,
        color: str | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        previous = self._web.clone()
        thought = self._web.add_root(
            title=ThoughtTitle(title),
            position=Position(x, y),
            color=BranchColor(color) if color else None,
            note=note,
        )
        self._commit_undo_point(previous)
        self._persist()
        return {
            "created": self._thought_to_dto(thought),
            "web": self.get_snapshot(),
        }

    def sprout_child_thought(
        self,
        *,
        parent_id: str,
        title: str = "New thought",
        x: float | None = None,
        y: float | None = None,
        color: str | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        pos = Position(x, y) if (x is not None and y is not None) else None
        previous = self._web.clone()
        thought = self._web.sprout_child(
            parent_id=ThoughtId(parent_id),
            title=ThoughtTitle(title),
            position=pos,
            color=BranchColor(color) if color else None,
            note=note,
        )
        self._commit_undo_point(previous)
        self._persist()
        return {
            "created": self._thought_to_dto(thought),
            "web": self.get_snapshot(),
        }

    def move_thought(
        self,
        *,
        thought_id: str,
        dx: float,
        dy: float,
        move_subtree: bool = True,
    ) -> dict[str, Any]:
        previous = self._web.clone()
        self._web.move_thought(
            ThoughtId(thought_id), dx=dx, dy=dy, move_subtree=move_subtree
        )
        self._commit_undo_point(previous)
        self._persist()
        return self.get_snapshot()

    def update_thought(
        self,
        *,
        thought_id: str,
        title: str | None = None,
        note: str | None = None,
        color: str | None = None,
        clear_color: bool = False,
        size: float | None = None,
        status: str | None = None,
        deadline: str | None = None,
        clear_deadline: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            previous = self._web.clone()
            thought = self._web.update_thought(
                ThoughtId(thought_id),
                title=ThoughtTitle(title) if title is not None else None,
                note=note,
                color=BranchColor(color) if color is not None else None,
                clear_color=clear_color,
                size=NodeSize(size) if size is not None else None,
                status=ThoughtStatus(status) if status is not None else None,
                deadline=Deadline(deadline) if deadline is not None else None,
                clear_deadline=clear_deadline,
            )
            self._commit_undo_point(previous)
            self._persist()
            return {
                "updated": self._thought_to_dto(thought),
                "web": self.get_snapshot(),
            }

    def reparent_thought(
        self, *, thought_id: str, new_parent_id: str | None
    ) -> dict[str, Any]:
        previous = self._web.clone()
        self._web.reparent_thought(
            ThoughtId(thought_id),
            ThoughtId(new_parent_id) if new_parent_id is not None else None,
        )
        self._commit_undo_point(previous)
        self._persist()
        return self.get_snapshot()

    def delete_thought(self, *, thought_id: str) -> dict[str, Any]:
        previous = self._web.clone()
        removed = self._web.delete_thought(ThoughtId(thought_id))
        self._commit_undo_point(previous)
        self._persist()
        return {
            "removedIds": [str(tid) for tid in removed],
            "web": self.get_snapshot(),
        }

    def toggle_cross_link(
        self, *, source_id: str, target_id: str, label: str = ""
    ) -> dict[str, Any]:
        previous = self._web.clone()
        created = self._web.toggle_cross_link(
            ThoughtId(source_id), ThoughtId(target_id), label=label
        )
        self._commit_undo_point(previous)
        self._persist()
        return {
            "linked": created,
            "web": self.get_snapshot(),
        }

    def search_thoughts(self, query: str) -> list[dict[str, Any]]:
        return [self._thought_to_dto(t) for t in self._web.search(query)]

    def get_thought_context(self, thought_id: str) -> dict[str, Any]:
        ctx = ThoughtContextBuilder.build(self._web, ThoughtId(thought_id))
        return {
            "thought": self._thought_to_dto(ctx.thought),
            "breadcrumbs": [
                {"id": str(a.id), "title": a.title.value} for a in ctx.ancestors
            ]
            + [{"id": str(ctx.thought.id), "title": ctx.thought.title.value}],
            "siblings": [
                {"id": str(s.id), "title": s.title.value} for s in ctx.siblings
            ],
            "children": [
                {"id": str(c.id), "title": c.title.value} for c in ctx.children
            ],
            "crossLinked": [
                {"id": str(x.id), "title": x.title.value} for x in ctx.cross_linked
            ],
        }

    def expand_thought(
        self,
        *,
        thought_id: str,
        advisor: ThoughtExpansionAdvisor,
        hint: str = "",
    ) -> dict[str, Any]:
        ctx = ThoughtContextBuilder.build(self._web, ThoughtId(thought_id))
        result = advisor.suggest_expansions(ctx, hint=hint)
        return {
            "advice": result.advice,
            "suggestions": [
                {"title": s.title, "note": s.note} for s in result.suggestions
            ],
            "provider": result.provider,
            "model": result.model,
        }

    def draft_thought_note(
        self,
        *,
        thought_id: str,
        advisor: ThoughtExpansionAdvisor,
        prompt: str = "",
    ) -> dict[str, Any]:
        tid = ThoughtId(thought_id)
        ctx = ThoughtContextBuilder.build(self._web, tid)
        drafted = advisor.draft_description(ctx, prompt=prompt)
        previous = self._web.clone()
        thought = self._web.update_thought(tid, note=drafted)
        self._commit_undo_point(previous)
        self._persist()
        return {
            "note": drafted,
            "updated": self._thought_to_dto(thought),
            "web": self.get_snapshot(),
        }

    def check_deadline_notifications(
        self,
        notifier: Notifier,
        *,
        now: datetime | None = None,
    ) -> list[dict[str, str]]:
        """Evaluate and dispatch any due 1w/24h/12h/6h deadline notifications."""
        current_time = now or datetime.now()
        sent: list[dict[str, str]] = []
        with self._lock:
            alerts = DeadlineNotificationService.evaluate_due_alerts(
                self._web, current_time
            )
            if not alerts:
                return sent

            for alert in alerts:
                try:
                    notifier.send(
                        title="Thought Web",
                        subtitle=f"{alert.thought_title} — {alert.milestone_label}",
                        body=f"Deadline: {alert.deadline_iso.replace('T', ' ')}",
                    )
                except Exception:
                    continue
                thought = self._web.get_thought(alert.thought_id)
                thought.mark_milestones_notified(alert.covered_milestones)
                sent.append(
                    {
                        "thoughtId": str(alert.thought_id),
                        "title": alert.thought_title,
                        "milestone": alert.milestone_key,
                    }
                )
            if sent:
                self._persist()
        return sent

    def _persist(self) -> None:
        self._repository.save(self._web)

    def _thought_to_dto(self, thought: Thought) -> dict[str, Any]:
        depth = self._web.depth_of(thought.id)
        return {
            "id": str(thought.id),
            "parentId": str(thought.parent_id) if thought.parent_id else None,
            "title": thought.title.value,
            "note": thought.note,
            "x": thought.position.x,
            "y": thought.position.y,
            "color": thought.color.hex if thought.color else None,
            "effectiveColor": self._web.effective_color(thought.id).hex,
            "size": thought.size.multiplier,
            "status": thought.status.value,
            "deadline": thought.deadline.iso if thought.deadline else None,
            "depth": depth,
            "scale": SpatialLayoutService.depth_scale(depth),
            "radius": round(
                SpatialLayoutService.node_radius(depth) * thought.size.multiplier, 2
            ),
            "createdAt": thought.created_at,
            "updatedAt": thought.updated_at,
        }
