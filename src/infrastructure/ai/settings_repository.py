"""Local persistence for Ollama (Qwen) AI settings."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.application import ThoughtExpansionAdvisor

from .ollama_advisor import OllamaThoughtExpansionAdvisor, list_ollama_models


class AiAdvisorError(Exception):
    """Raised when the AI advisor cannot be configured or fails."""


@dataclass
class AiSettings:
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.5:9b"

    def to_public_dict(self, *, include_ollama_models: bool = True) -> dict[str, Any]:
        return {
            "ollamaUrl": self.ollama_url,
            "ollamaModel": self.ollama_model,
            "ollamaModels": (
                list_ollama_models(self.ollama_url) if include_ollama_models else []
            ),
        }


class AiSettingsRepository:
    """Stores local Ollama/Qwen settings in data/ai_settings.json."""

    def __init__(self, file_path: str | Path) -> None:
        self._path = Path(file_path)

    def load(self) -> AiSettings:
        if not self._path.exists():
            return AiSettings()
        try:
            with self._path.open("r", encoding="utf-8") as f:
                raw = json.load(f)
        except (json.JSONDecodeError, OSError):
            return AiSettings()

        return AiSettings(
            ollama_url=str(raw.get("ollamaUrl") or "http://127.0.0.1:11434"),
            ollama_model=str(raw.get("ollamaModel") or "qwen3.5:9b"),
        )

    def save(self, settings: AiSettings) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "ollamaUrl": settings.ollama_url,
            "ollamaModel": settings.ollama_model,
        }
        tmp_path = self._path.with_suffix(self._path.suffix + ".tmp")
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, self._path)

    def update(self, patch: dict[str, Any]) -> AiSettings:
        current = self.load()
        if "ollamaUrl" in patch and str(patch["ollamaUrl"]).strip():
            current.ollama_url = str(patch["ollamaUrl"]).strip()
        if "ollamaModel" in patch and str(patch["ollamaModel"]).strip():
            current.ollama_model = str(patch["ollamaModel"]).strip()
        self.save(current)
        return current

    def build_advisor(self) -> ThoughtExpansionAdvisor:
        settings = self.load()
        return OllamaThoughtExpansionAdvisor(
            base_url=settings.ollama_url,
            model=settings.ollama_model,
        )
