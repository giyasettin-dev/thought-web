"""Local Ollama adapter (Qwen) implementing ThoughtExpansionAdvisor."""

from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.request

from src.domain import ExpansionResult, ThoughtContext

from .prompts import (
    build_description_prompt,
    build_expansion_prompt,
    clean_plain_text,
    parse_expansion_json,
)


def _build_ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if ctx.cert_store_stats().get("x509_ca", 0) > 0:
        return ctx
    try:
        import certifi  # type: ignore

        ctx.load_verify_locations(cafile=certifi.where())
        return ctx
    except Exception:
        pass
    for ca_path in (
        "/etc/ssl/cert.pem",
        "/opt/homebrew/etc/openssl@3/cert.pem",
        "/usr/local/etc/openssl@3/cert.pem",
    ):
        if os.path.exists(ca_path):
            ctx.load_verify_locations(cafile=ca_path)
            return ctx
    return ctx


class OllamaThoughtExpansionAdvisor:
    """Calls a local Ollama server (Qwen) via its /api/chat endpoint."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "qwen3.5:9b",
        timeout: float = 45.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout

    def suggest_expansions(
        self, context: ThoughtContext, hint: str = ""
    ) -> ExpansionResult:
        system_prompt, user_prompt = build_expansion_prompt(context, hint=hint)
        content = self._chat(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            json_mode=True,
            max_tokens=600,
            temperature=0.7,
        )
        try:
            return parse_expansion_json(content, provider="ollama", model=self._model)
        except (json.JSONDecodeError, ValueError) as exc:
            raise RuntimeError(
                f"Ollama returned non-JSON output for model '{self._model}'."
            ) from exc

    def draft_description(self, context: ThoughtContext, prompt: str = "") -> str:
        system_prompt, user_prompt = build_description_prompt(context, prompt=prompt)
        content = clean_plain_text(
            self._chat(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                json_mode=False,
                max_tokens=360,
                temperature=0.6,
            )
        )
        if not content:
            raise RuntimeError("Ollama returned an empty description.")
        return content

    def _chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool,
        max_tokens: int,
        temperature: float,
    ) -> str:
        payload: dict[str, object] = {
            "model": self._model,
            "stream": False,
            "think": False,
            "options": {"num_predict": max_tokens, "temperature": temperature},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            payload["format"] = "json"

        req = urllib.request.Request(
            f"{self._base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                req, timeout=self._timeout, context=_build_ssl_context()
            ) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace").strip()
            raise RuntimeError(
                f"Ollama error ({exc.code}): {detail or exc.reason}"
            ) from exc
        except TimeoutError as exc:
            raise RuntimeError(
                f"Ollama timed out after {int(self._timeout)}s on '{self._model}'."
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Could not reach Ollama at {self._base_url}. "
                "Make sure Ollama is running and the model is pulled."
            ) from exc

        content = str(body.get("message", {}).get("content", ""))
        if not content:
            raise RuntimeError("Ollama returned an empty response.")
        return content


def list_ollama_models(
    base_url: str = "http://127.0.0.1:11434", timeout: float = 1.5
) -> list[str]:
    """Return locally pulled Ollama model names, or [] if Ollama isn't running."""
    url = f"{base_url.rstrip('/')}/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return [
            str(m["name"])
            for m in data.get("models", [])
            if isinstance(m, dict) and m.get("name")
        ]
    except Exception:
        return []
