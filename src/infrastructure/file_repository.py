"""Local JSON file implementation of ThoughtWebRepository."""

from __future__ import annotations

import json
import os
from pathlib import Path

from src.domain import ThoughtWeb

from .json_serializer import JsonThoughtWebSerializer
from .seed import create_seed_thought_web


class LocalJsonThoughtWebRepository:
    """Persists the ThoughtWeb aggregate to a human-readable local JSON file."""

    def __init__(self, file_path: str | Path, *, seed_if_missing: bool = True) -> None:
        self._path = Path(file_path)
        self._seed_if_missing = seed_if_missing

    @property
    def file_path(self) -> Path:
        return self._path

    def load(self) -> ThoughtWeb:
        if not self._path.exists():
            web = create_seed_thought_web() if self._seed_if_missing else ThoughtWeb()
            self.save(web)
            return web

        with self._path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return JsonThoughtWebSerializer.from_dict(data)

    def save(self, web: ThoughtWeb) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = JsonThoughtWebSerializer.to_dict(web)
        tmp_path = self._path.with_suffix(self._path.suffix + ".tmp")
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp_path, self._path)
