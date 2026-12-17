"""Unit tests for Deadlines, Ongoing/Finished status, and 1w/24h/12h/6h notifications."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from src.application import ThoughtWebApplicationService
from src.infrastructure import LocalJsonThoughtWebRepository


class RecordingNotifier:
    def __init__(self) -> None:
        self.messages: list[dict[str, str]] = []

    def send(self, *, title: str, subtitle: str, body: str) -> None:
        self.messages.append({"title": title, "subtitle": subtitle, "body": body})


class TestDeadlinesAndNotifications(unittest.TestCase):
    def test_fires_1w_24h_12h_6h_milestones_without_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = LocalJsonThoughtWebRepository(
                Path(tmpdir) / "thoughts.json", seed_if_missing=False
            )
            service = ThoughtWebApplicationService(repo)
            notifier = RecordingNotifier()

            deadline_dt = datetime(2026, 12, 30, 18, 0)
            created = service.create_root_thought(title="Launch v1", x=0, y=0)["created"]
            service.update_thought(
                thought_id=created["id"],
                deadline=deadline_dt.strftime("%Y-%m-%dT%H:%M"),
            )

            # 8 days before -> no alert yet
            sent = service.check_deadline_notifications(
                notifier, now=deadline_dt - timedelta(days=8)
            )
            self.assertEqual(sent, [])

            # 6 days 23h before -> 1w milestone fires once
            sent = service.check_deadline_notifications(
                notifier, now=deadline_dt - timedelta(days=6, hours=23)
            )
            self.assertEqual([s["milestone"] for s in sent], ["1w"])
            # Repeated check does not duplicate
            self.assertEqual(
                service.check_deadline_notifications(
                    notifier, now=deadline_dt - timedelta(days=5)
                ),
                [],
            )

            # 23h before -> 24h milestone
            sent = service.check_deadline_notifications(
                notifier, now=deadline_dt - timedelta(hours=23)
            )
            self.assertEqual([s["milestone"] for s in sent], ["24h"])

            # 11h before -> 12h milestone
            sent = service.check_deadline_notifications(
                notifier, now=deadline_dt - timedelta(hours=11)
            )
            self.assertEqual([s["milestone"] for s in sent], ["12h"])

            # 5h before -> 6h milestone
            sent = service.check_deadline_notifications(
                notifier, now=deadline_dt - timedelta(hours=5)
            )
            self.assertEqual([s["milestone"] for s in sent], ["6h"])
            self.assertEqual(len(notifier.messages), 4)

    def test_finished_status_silences_notifications_and_persists(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "thoughts.json"
            repo = LocalJsonThoughtWebRepository(path, seed_if_missing=False)
            service = ThoughtWebApplicationService(repo)
            notifier = RecordingNotifier()

            deadline_dt = datetime(2026, 12, 20, 12, 0)
            created = service.create_root_thought(title="Done Task", x=0, y=0)["created"]
            service.update_thought(
                thought_id=created["id"],
                deadline=deadline_dt.strftime("%Y-%m-%dT%H:%M"),
                status="finished",
            )

            sent = service.check_deadline_notifications(
                notifier, now=deadline_dt - timedelta(hours=5)
            )
            self.assertEqual(sent, [])
            self.assertEqual(len(notifier.messages), 0)

            reloaded = ThoughtWebApplicationService(
                LocalJsonThoughtWebRepository(path, seed_if_missing=False)
            )
            t = reloaded.get_snapshot()["thoughts"][0]
            self.assertEqual(t["status"], "finished")
            self.assertEqual(t["deadline"], "2026-12-20T12:00")


if __name__ == "__main__":
    unittest.main()
