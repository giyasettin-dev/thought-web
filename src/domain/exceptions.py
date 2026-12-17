"""Domain-specific exceptions expressing ThoughtWeb invariant violations."""


class DomainError(Exception):
    """Base exception for all domain rule violations."""


class ThoughtNotFoundError(DomainError):
    """Raised when referencing a ThoughtId that does not exist in the web."""

    def __init__(self, thought_id: str) -> None:
        super().__init__(f"Thought '{thought_id}' does not exist in this web.")
        self.thought_id = thought_id


class CircularHierarchyError(DomainError):
    """Raised when reparenting a thought would create a cycle."""

    def __init__(self, thought_id: str, target_parent_id: str) -> None:
        super().__init__(
            f"Cannot nest '{thought_id}' under '{target_parent_id}': would create a cycle."
        )


class InvalidCrossLinkError(DomainError):
    """Raised when creating an invalid cross-link (e.g. linking a thought to itself)."""
