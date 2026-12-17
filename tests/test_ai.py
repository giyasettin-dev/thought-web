"""Unit tests for AI prompt building, JSON parsing, settings, and expand use case."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.application import ThoughtWebApplicationService
from src.domain import (
    ExpansionResult,
    Position,
    SuggestedThought,
    ThoughtContext,
    ThoughtContextBuilder,
    ThoughtTitle,
    ThoughtWeb,
)
from src.infrastructure import LocalJsonThoughtWebRepository
from src.infrastructure.ai import (
    AiSettingsRepository,
    build_expansion_prompt,
    parse_expansion_json,
)


class FakeAdvisor:
    def suggest_expansions(
        self, context: ThoughtContext, hint: str = ""
    ) -> ExpansionResult:
        return ExpansionResult(
            advice=f"Consider narrowing '{context.thought.title.value}'.",
            suggestions=(
                SuggestedThought(title="First Step", note=f"Hint: {hint}"),
                SuggestedThought(title="Edge Cases", note="Check failure modes."),
            ),
            provider="fake",
            model="test-model",
        )

    def draft_description(self, context: ThoughtContext, prompt: str = "") -> str:
        path = " > ".join(context.breadcrumb_titles())
        extra = f" ({prompt})" if prompt else ""
        return f"Focused node for {path}{extra}."


class TestAiExpansion(unittest.TestCase):
    def test_prompt_includes_hierarchy_siblings_children_and_hint(self) -> None:
        web = ThoughtWeb()
        root = web.add_root(ThoughtTitle("Music"), Position(0, 0), note="Personal EP")
        track = web.sprout_child(root.id, ThoughtTitle("Track 1"), note="Ambient intro")
        web.sprout_child(root.id, ThoughtTitle("Track 2"))
        web.sprout_child(track.id, ThoughtTitle("Synth Pad"))

        ctx = ThoughtContextBuilder.build(web, track.id)
        _, user_prompt = build_expansion_prompt(ctx, hint="focus on rhythm")

        self.assertIn("Music > Track 1", user_prompt)
        self.assertIn("Personal EP", user_prompt)
        self.assertIn("Track 2", user_prompt)
        self.assertIn("Synth Pad", user_prompt)
        self.assertIn("focus on rhythm", user_prompt)

    def test_parse_expansion_json_handles_qwen_think_tags_and_fences(self) -> None:
        raw = """<think>
Let me brainstorm three angles carefully.
</think>
```json
{
  "advice": "Break this into testable milestones.",
  "suggestions": [
    {"title": "Prototype Core", "note": "Build the smallest loop first."},
    {"title": "User Feedback", "note": "Test with real notes."}
  ]
}
```"""
        result = parse_expansion_json(raw, provider="ollama", model="qwen3:8b")
        self.assertEqual(result.provider, "ollama")
        self.assertEqual(result.model, "qwen3:8b")
        self.assertEqual(result.advice, "Break this into testable milestones.")
        self.assertEqual(len(result.suggestions), 2)
        self.assertEqual(result.suggestions[0].title, "Prototype Core")

    def test_application_expand_thought_delegates_to_advisor_port(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = LocalJsonThoughtWebRepository(
                Path(tmpdir) / "thoughts.json", seed_if_missing=False
            )
            service = ThoughtWebApplicationService(repo)
            created = service.create_root_thought(title="App Idea", x=0, y=0)["created"]

            res = service.expand_thought(
                thought_id=created["id"], advisor=FakeAdvisor(), hint="mvp"
            )
            self.assertEqual(res["provider"], "fake")
            self.assertEqual(len(res["suggestions"]), 2)
            self.assertEqual(res["suggestions"][0]["note"], "Hint: mvp")

    def test_application_draft_thought_note_persists_and_is_undoable(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = LocalJsonThoughtWebRepository(
                Path(tmpdir) / "thoughts.json", seed_if_missing=False
            )
            service = ThoughtWebApplicationService(repo)
            root = service.create_root_thought(title="Music", x=0, y=0)["created"]
            child = service.sprout_child_thought(parent_id=root["id"], title="Chorus")["created"]

            res = service.draft_thought_note(
                thought_id=child["id"],
                advisor=FakeAdvisor(),
                prompt="make it melodic",
            )
            self.assertEqual(
                res["note"], "Focused node for Music > Chorus (make it melodic)."
            )
            self.assertEqual(
                res["updated"]["note"],
                "Focused node for Music > Chorus (make it melodic).",
            )

            undone = service.undo()["web"]
            reverted = [t for t in undone["thoughts"] if t["id"] == child["id"]][0]
            self.assertEqual(reverted["note"], "")

    def test_ai_settings_repository_persists_ollama_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            settings_path = Path(tmpdir) / "ai_settings.json"
            repo = AiSettingsRepository(settings_path)
            repo.update(
                {
                    "ollamaModel": "qwen3.5:9b",
                    "ollamaUrl": "http://127.0.0.1:11434",
                }
            )
            loaded = repo.load()
            self.assertEqual(loaded.ollama_model, "qwen3.5:9b")
            self.assertEqual(loaded.ollama_url, "http://127.0.0.1:11434")
            public = loaded.to_public_dict(include_ollama_models=False)
            self.assertEqual(public["ollamaModel"], "qwen3.5:9b")


if __name__ == "__main__":
    unittest.main()
