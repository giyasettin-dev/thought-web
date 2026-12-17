"""Integration tests for Application Service + Local JSON File Repository."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.application import ThoughtWebApplicationService
from src.infrastructure import LocalJsonThoughtWebRepository, create_seed_thought_web


class TestThoughtWebApplication(unittest.TestCase):
    def test_persists_and_reloads_from_local_json_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = Path(tmpdir) / "thoughts.json"
            repo = LocalJsonThoughtWebRepository(json_path, seed_if_missing=False)
            service = ThoughtWebApplicationService(repo)

            root_res = service.create_root_thought(title="Life", x=10, y=20)
            root_id = root_res["created"]["id"]

            child_res = service.sprout_child_thought(
                parent_id=root_id, title="Health", note="Daily walks"
            )
            child_id = child_res["created"]["id"]

            other_res = service.create_root_thought(title="Work", x=300, y=50)
            other_id = other_res["created"]["id"]

            service.toggle_cross_link(source_id=child_id, target_id=other_id)
            service.update_thought(thought_id=child_id, note="Daily walks + sleep", size=1.75)

            # Reload from disk into a fresh service instance
            reloaded = ThoughtWebApplicationService(
                LocalJsonThoughtWebRepository(json_path, seed_if_missing=False)
            )
            snap = reloaded.get_snapshot()
            self.assertEqual(len(snap["thoughts"]), 3)
            self.assertEqual(len(snap["crossLinks"]), 1)

            matches = reloaded.search_thoughts("sleep")
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0]["id"], child_id)
            self.assertEqual(matches[0]["size"], 1.75)

    def test_undo_reverts_mutations_and_persists_to_disk(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = Path(tmpdir) / "thoughts.json"
            repo = LocalJsonThoughtWebRepository(json_path, seed_if_missing=False)
            service = ThoughtWebApplicationService(repo)

            self.assertFalse(service.get_snapshot()["canUndo"])
            created = service.create_root_thought(title="Idea", x=0, y=0)["created"]
            self.assertTrue(service.get_snapshot()["canUndo"])

            service.delete_thought(thought_id=created["id"])
            self.assertEqual(len(service.get_snapshot()["thoughts"]), 0)

            # Undo delete -> thought comes back and is saved to disk
            undo_res = service.undo()
            self.assertTrue(undo_res["undone"])
            self.assertEqual(len(undo_res["web"]["thoughts"]), 1)

            reloaded = ThoughtWebApplicationService(
                LocalJsonThoughtWebRepository(json_path, seed_if_missing=False)
            )
            self.assertEqual(len(reloaded.get_snapshot()["thoughts"]), 1)

            # Undo create -> back to empty, canUndo becomes False
            service.undo()
            self.assertEqual(len(service.get_snapshot()["thoughts"]), 0)
            self.assertFalse(service.get_snapshot()["canUndo"])
            self.assertTrue(service.get_snapshot()["canRedo"])

            # Redo restores the created thought
            redo_res = service.redo()
            self.assertTrue(redo_res["redone"])
            self.assertEqual(len(redo_res["web"]["thoughts"]), 1)
            self.assertTrue(redo_res["web"]["canUndo"])
            self.assertTrue(redo_res["web"]["canRedo"])

            # New mutation clears redo stack
            service.create_root_thought(title="Second", x=50, y=50)
            self.assertFalse(service.get_snapshot()["canRedo"])

    def test_reset_web_empty_and_seed_are_undoable(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = Path(tmpdir) / "thoughts.json"
            repo = LocalJsonThoughtWebRepository(json_path, seed_if_missing=False)
            service = ThoughtWebApplicationService(
                repo, seed_factory=create_seed_thought_web
            )

            service.create_root_thought(title="Keep Me", x=0, y=0)
            cleared = service.reset_web(mode="empty")
            self.assertEqual(len(cleared["thoughts"]), 0)
            self.assertTrue(cleared["canUndo"])

            # Undo restores previous web
            restored = service.undo()["web"]
            self.assertEqual(len(restored["thoughts"]), 1)
            self.assertEqual(restored["thoughts"][0]["title"], "Keep Me")

            # Seed reset populates starter thoughts
            seeded = service.reset_web(mode="seed")
            self.assertGreater(len(seeded["thoughts"]), 5)


if __name__ == "__main__":
    unittest.main()
