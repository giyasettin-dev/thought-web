"""Application Layer Ports (Interfaces) implemented by Infrastructure adapters."""

from __future__ import annotations

from typing import Protocol

from src.domain import ExpansionResult, ThoughtContext, ThoughtWeb


class ThoughtWebRepository(Protocol):
    """Persistence port for loading and saving the ThoughtWeb aggregate."""

    def load(self) -> ThoughtWeb:
        ...

    def save(self, web: ThoughtWeb) -> None:
        ...


class ThoughtExpansionAdvisor(Protocol):
    """Port for AI-assisted thought expansion and description drafting."""

    def suggest_expansions(
        self, context: ThoughtContext, hint: str = ""
    ) -> ExpansionResult:
        ...

    def draft_description(self, context: ThoughtContext, prompt: str = "") -> str:
        ...


class Notifier(Protocol):
    """Port for delivering OS-level deadline notifications."""

    def send(self, *, title: str, subtitle: str, body: str) -> None:
        ...
