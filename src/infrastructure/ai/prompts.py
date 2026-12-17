"""Prompt construction and robust JSON parsing for AI thought expansion."""

from __future__ import annotations

import json
import re

from src.domain import ExpansionResult, SuggestedThought, ThoughtContext

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)

SYSTEM_PROMPT = (
    "You are a concise, thoughtful thinking partner inside a spatial thought-mapping app. "
    "Given a thought and its surrounding hierarchy context, return ONLY valid JSON with this exact shape:\n"
    '{"advice": "1-2 crisp sentences of perspective or a guiding question", '
    '"suggestions": [{"title": "Short 2-6 word title", "note": "1-2 sentence concrete explanation"}]}\n'
    "Rules:\n"
    "- Provide 3 to 5 distinct, non-repetitive suggestions that expand the target thought.\n"
    "- Do NOT duplicate existing children or siblings.\n"
    "- Keep titles concise and scannable.\n"
    "- Respond in the same language as the target thought unless the user hint asks otherwise.\n"
    "- Output ONLY the JSON object, with no extra commentary."
)


DESCRIPTION_SYSTEM_PROMPT = (
    "You are a concise, clear thinking partner inside a spatial thought-mapping app. "
    "Write a crisp 2-4 sentence description for the target thought based on its parents, "
    "siblings, existing children, cross-links, and any rough notes already written. "
    "The goal is to clarify what this node means, its role in the bigger project, and any key "
    "connections so future sub-thoughts can build on it cleanly.\n"
    "Rules:\n"
    "- Return ONLY the plain-text description (no markdown headings, no JSON, no quotes).\n"
    "- Keep it concise, grounded, and specific (2-4 sentences).\n"
    "- Respond in the same language as the target thought."
)


def build_description_prompt(
    context: ThoughtContext, prompt: str = ""
) -> tuple[str, str]:
    """Assemble (system_prompt, user_prompt) for drafting a node's description."""
    lines: list[str] = []
    path = " > ".join(context.breadcrumb_titles())
    lines.append(f"Hierarchy path: {path}")
    lines.append(f"Target thought: {context.thought.title.value}")
    if context.thought.note.strip():
        lines.append(f"Existing description (refine and enrich): {context.thought.note.strip()}")

    if context.ancestors:
        anc_lines = [
            f"- {a.title.value}: {a.note.strip() or '(no description yet)'}"
            for a in context.ancestors
        ]
        lines.append("Ancestors (broadest to immediate parent):\n" + "\n".join(anc_lines))

    if context.siblings:
        sibs = ", ".join(s.title.value for s in context.siblings[:12])
        lines.append(f"Sibling thoughts: {sibs}")

    if context.children:
        child_lines = [
            f"- {c.title.value}" + (f": {c.note.strip()}" if c.note.strip() else "")
            for c in context.children[:12]
        ]
        lines.append("Child thoughts nested inside:\n" + "\n".join(child_lines))

    if context.cross_linked:
        cross_lines = [
            f"- {x.title.value}" + (f": {x.note.strip()}" if x.note.strip() else "")
            for x in context.cross_linked[:8]
        ]
        lines.append("Cross-linked thoughts:\n" + "\n".join(cross_lines))

    if prompt.strip():
        lines.append(
            f"Additional context / instructions from the user (incorporate this prominently): {prompt.strip()}"
        )

    lines.append(
        "Write a clear 2-4 sentence description for the target thought that weaves together the user's extra context and the surrounding hierarchy."
    )
    return DESCRIPTION_SYSTEM_PROMPT, "\n\n".join(lines)


def clean_plain_text(raw_text: str) -> str:
    """Strip any reasoning tags or accidental surrounding quotes from plain text."""
    cleaned = _THINK_BLOCK_RE.sub("", raw_text).strip()
    fence_match = _CODE_FENCE_RE.search(cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ('"', "'"):
        cleaned = cleaned[1:-1].strip()
    return cleaned


def build_expansion_prompt(context: ThoughtContext, hint: str = "") -> tuple[str, str]:
    """Assemble (system_prompt, user_prompt) from a ThoughtContext snapshot."""
    lines: list[str] = []
    path = " > ".join(context.breadcrumb_titles())
    lines.append(f"Hierarchy path: {path}")
    lines.append(f"Target thought: {context.thought.title.value}")
    if context.thought.note.strip():
        lines.append(f"Current notes: {context.thought.note.strip()}")

    if context.ancestors:
        ancestor_notes = [
            f"- {a.title.value}: {a.note.strip()}"
            for a in context.ancestors
            if a.note.strip()
        ]
        if ancestor_notes:
            lines.append("Parent context:\n" + "\n".join(ancestor_notes))

    if context.siblings:
        sibs = ", ".join(s.title.value for s in context.siblings[:12])
        lines.append(f"Sibling thoughts (avoid duplicating): {sibs}")

    if context.children:
        kids = ", ".join(c.title.value for c in context.children[:12])
        lines.append(f"Existing child thoughts (expand beyond these): {kids}")

    if context.cross_linked:
        linked = ", ".join(x.title.value for x in context.cross_linked[:8])
        lines.append(f"Cross-linked thoughts from other branches: {linked}")

    if hint.strip():
        lines.append(f"User focus / direction: {hint.strip()}")

    lines.append(
        "Suggest how to expand this target thought with brief advice and 3-5 concrete child thoughts."
    )
    return SYSTEM_PROMPT, "\n\n".join(lines)


def parse_expansion_json(
    raw_text: str, *, provider: str, model: str
) -> ExpansionResult:
    """Extract an ExpansionResult cleanly from raw model output."""
    cleaned = _THINK_BLOCK_RE.sub("", raw_text).strip()
    fence_match = _CODE_FENCE_RE.search(cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    # Fallback: locate the outermost JSON object if extra text wraps it
    if not cleaned.startswith("{"):
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]

    data = json.loads(cleaned)
    advice = str(data.get("advice", "")).strip()
    raw_suggestions = data.get("suggestions", [])

    suggestions: list[SuggestedThought] = []
    if isinstance(raw_suggestions, list):
        for item in raw_suggestions[:6]:
            if isinstance(item, dict):
                title = str(item.get("title", "")).strip()
                note = str(item.get("note", "")).strip()
                if title:
                    suggestions.append(SuggestedThought(title=title[:200], note=note))
            elif isinstance(item, str) and item.strip():
                suggestions.append(SuggestedThought(title=item.strip()[:200], note=""))

    return ExpansionResult(
        advice=advice,
        suggestions=tuple(suggestions),
        provider=provider,
        model=model,
    )
