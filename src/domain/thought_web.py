"""ThoughtWeb Aggregate Root enforcing all hierarchy and linking invariants."""

from __future__ import annotations

from typing import Iterable

from .entities import CrossLink, Thought
from .exceptions import (
    CircularHierarchyError,
    InvalidCrossLinkError,
    ThoughtNotFoundError,
)
from .services import SpatialLayoutService
from .value_objects import (
    BranchColor,
    Deadline,
    NodeSize,
    Position,
    ThoughtId,
    ThoughtStatus,
    ThoughtTitle,
)


class ThoughtWeb:
    """Aggregate root managing all Thoughts and CrossLinks as a consistent graph."""

    def __init__(
        self,
        thoughts: Iterable[Thought] = (),
        cross_links: Iterable[CrossLink] = (),
    ) -> None:
        self._thoughts: dict[ThoughtId, Thought] = {}
        self._cross_links: list[CrossLink] = []

        for thought in thoughts:
            self._thoughts[thought.id] = thought

        for link in cross_links:
            if link.source_id in self._thoughts and link.target_id in self._thoughts:
                if link.source_id != link.target_id and not self._has_link(
                    link.source_id, link.target_id
                ):
                    self._cross_links.append(link)

    # --- Queries ---

    def all_thoughts(self) -> list[Thought]:
        return list(self._thoughts.values())

    def all_cross_links(self) -> list[CrossLink]:
        return list(self._cross_links)

    def clone(self) -> ThoughtWeb:
        """Create an independent deep copy of this aggregate for snapshotting."""
        cloned_thoughts = [
            Thought(
                id=t.id,
                title=t.title,
                position=t.position,
                parent_id=t.parent_id,
                note=t.note,
                color=t.color,
                size=t.size,
                status=t.status,
                deadline=t.deadline,
                notified_milestones=t.notified_milestones,
                created_at=t.created_at,
                updated_at=t.updated_at,
            )
            for t in self._thoughts.values()
        ]
        return ThoughtWeb(thoughts=cloned_thoughts, cross_links=self._cross_links)

    def get_thought(self, thought_id: ThoughtId) -> Thought:
        thought = self._thoughts.get(thought_id)
        if thought is None:
            raise ThoughtNotFoundError(str(thought_id))
        return thought

    def roots(self) -> list[Thought]:
        return [t for t in self._thoughts.values() if t.parent_id is None]

    def children_of(self, parent_id: ThoughtId) -> list[Thought]:
        self.get_thought(parent_id)
        return [t for t in self._thoughts.values() if t.parent_id == parent_id]

    def ancestors_of(self, thought_id: ThoughtId) -> list[Thought]:
        """Return ancestors ordered from root down to immediate parent."""
        current = self.get_thought(thought_id)
        chain: list[Thought] = []
        visited: set[ThoughtId] = {thought_id}
        while current.parent_id is not None:
            if current.parent_id in visited:
                break
            parent = self._thoughts.get(current.parent_id)
            if parent is None:
                break
            visited.add(parent.id)
            chain.append(parent)
            current = parent
        chain.reverse()
        return chain

    def descendants_of(self, thought_id: ThoughtId) -> list[Thought]:
        """Return all nested descendants of a thought (breadth-first)."""
        self.get_thought(thought_id)
        result: list[Thought] = []
        queue: list[ThoughtId] = [thought_id]
        visited: set[ThoughtId] = {thought_id}
        while queue:
            current_id = queue.pop(0)
            for candidate in self._thoughts.values():
                if candidate.parent_id == current_id and candidate.id not in visited:
                    visited.add(candidate.id)
                    result.append(candidate)
                    queue.append(candidate.id)
        return result

    def depth_of(self, thought_id: ThoughtId) -> int:
        return len(self.ancestors_of(thought_id))

    def effective_color(self, thought_id: ThoughtId) -> BranchColor:
        """Return the thought's own color, or inherit from its nearest colored ancestor."""
        thought = self.get_thought(thought_id)
        if thought.color is not None:
            return thought.color
        for ancestor in reversed(self.ancestors_of(thought_id)):
            if ancestor.color is not None:
                return ancestor.color
        return BranchColor.default()

    def cross_linked_ids_of(self, thought_id: ThoughtId) -> list[ThoughtId]:
        self.get_thought(thought_id)
        ids: list[ThoughtId] = []
        for link in self._cross_links:
            other = link.other_end(thought_id)
            if other is not None:
                ids.append(other)
        return ids

    def search(self, query: str) -> list[Thought]:
        q = query.strip().lower()
        if not q:
            return self.all_thoughts()
        return [
            t
            for t in self._thoughts.values()
            if q in t.title.value.lower() or q in t.note.lower()
        ]

    # --- Commands (Domain Mutations) ---

    def add_root(
        self,
        title: ThoughtTitle,
        position: Position,
        color: BranchColor | None = None,
        note: str = "",
        thought_id: ThoughtId | None = None,
    ) -> Thought:
        chosen_color = color or BranchColor.for_index(len(self.roots()))
        thought = Thought(
            id=thought_id or ThoughtId.generate(),
            title=title,
            position=position,
            parent_id=None,
            note=note,
            color=chosen_color,
        )
        self._thoughts[thought.id] = thought
        return thought

    def sprout_child(
        self,
        parent_id: ThoughtId,
        title: ThoughtTitle,
        position: Position | None = None,
        color: BranchColor | None = None,
        note: str = "",
        thought_id: ThoughtId | None = None,
    ) -> Thought:
        parent = self.get_thought(parent_id)
        if position is None:
            siblings = self.children_of(parent_id)
            grandparent_pos = (
                self._thoughts[parent.parent_id].position
                if parent.parent_id and parent.parent_id in self._thoughts
                else None
            )
            position = SpatialLayoutService.compute_child_position(
                parent_pos=parent.position,
                parent_depth=self.depth_of(parent_id),
                existing_sibling_positions=[s.position for s in siblings],
                grandparent_pos=grandparent_pos,
            )

        child = Thought(
            id=thought_id or ThoughtId.generate(),
            title=title,
            position=position,
            parent_id=parent_id,
            note=note,
            color=color,
        )
        self._thoughts[child.id] = child
        return child

    def move_thought(
        self,
        thought_id: ThoughtId,
        dx: float,
        dy: float,
        move_subtree: bool = True,
    ) -> list[Thought]:
        thought = self.get_thought(thought_id)
        affected = [thought]
        if move_subtree:
            affected.extend(self.descendants_of(thought_id))
        for item in affected:
            item.move_by(dx, dy)
        return affected

    def update_thought(
        self,
        thought_id: ThoughtId,
        *,
        title: ThoughtTitle | None = None,
        note: str | None = None,
        color: BranchColor | None = None,
        clear_color: bool = False,
        size: NodeSize | None = None,
        status: ThoughtStatus | None = None,
        deadline: Deadline | None = None,
        clear_deadline: bool = False,
    ) -> Thought:
        thought = self.get_thought(thought_id)
        if title is not None:
            thought.rename(title)
        if note is not None:
            thought.update_note(note)
        if clear_color:
            thought.set_color(None)
        elif color is not None:
            thought.set_color(color)
        if size is not None:
            thought.resize(size)
        if status is not None:
            thought.set_status(status)
        if clear_deadline:
            thought.set_deadline(None)
        elif deadline is not None:
            thought.set_deadline(deadline)
        return thought

    def reparent_thought(
        self,
        thought_id: ThoughtId,
        new_parent_id: ThoughtId | None,
    ) -> Thought:
        thought = self.get_thought(thought_id)
        if new_parent_id is not None:
            self.get_thought(new_parent_id)
            if new_parent_id == thought_id:
                raise CircularHierarchyError(str(thought_id), str(new_parent_id))
            descendant_ids = {d.id for d in self.descendants_of(thought_id)}
            if new_parent_id in descendant_ids:
                raise CircularHierarchyError(str(thought_id), str(new_parent_id))

        thought.parent_id = new_parent_id
        return thought

    def delete_thought(self, thought_id: ThoughtId) -> list[ThoughtId]:
        """Delete a thought, its entire nested subtree, and any dangling cross-links."""
        self.get_thought(thought_id)
        to_remove = {thought_id} | {d.id for d in self.descendants_of(thought_id)}
        for tid in to_remove:
            del self._thoughts[tid]
        self._cross_links = [
            link
            for link in self._cross_links
            if link.source_id not in to_remove and link.target_id not in to_remove
        ]
        return list(to_remove)

    def toggle_cross_link(
        self,
        source_id: ThoughtId,
        target_id: ThoughtId,
        label: str = "",
    ) -> bool:
        """Connect two thoughts if unlinked, or remove the link if already connected.

        Returns True if a link was created, False if an existing link was removed.
        """
        self.get_thought(source_id)
        self.get_thought(target_id)
        if source_id == target_id:
            raise InvalidCrossLinkError("Cannot cross-link a thought to itself.")

        for idx, existing in enumerate(self._cross_links):
            if existing.connects(source_id, target_id):
                self._cross_links.pop(idx)
                return False

        self._cross_links.append(
            CrossLink(source_id=source_id, target_id=target_id, label=label.strip())
        )
        return True

    def _has_link(self, a: ThoughtId, b: ThoughtId) -> bool:
        return any(link.connects(a, b) for link in self._cross_links)
