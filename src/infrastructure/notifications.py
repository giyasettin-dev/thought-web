"""macOS Notification Center adapter and background deadline watcher."""

from __future__ import annotations

import subprocess
import threading

from src.application import Notifier, ThoughtWebApplicationService


def _escape_applescript(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


class MacOsNotifier:
    """Delivers native macOS Notification Center alerts via osascript."""

    def send(self, *, title: str, subtitle: str, body: str) -> None:
        script = (
            f'display notification "{_escape_applescript(body)}" '
            f'with title "{_escape_applescript(title)}" '
            f'subtitle "{_escape_applescript(subtitle)}" '
            f'sound name "Glass"'
        )
        subprocess.run(
            ["osascript", "-e", script],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )


class DeadlineWatcher:
    """Lightweight daemon thread checking due deadline milestones every 60 seconds."""

    def __init__(
        self,
        service: ThoughtWebApplicationService,
        notifier: Notifier,
        *,
        interval_seconds: float = 60.0,
    ) -> None:
        self._service = service
        self._notifier = notifier
        self._interval = interval_seconds
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._run_loop, name="thought-web-deadlines", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def _run_loop(self) -> None:
        # Check shortly after startup, then every interval_seconds
        self._stop_event.wait(3.0)
        while not self._stop_event.is_set():
            try:
                self._service.check_deadline_notifications(self._notifier)
            except Exception:
                pass
            self._stop_event.wait(self._interval)
