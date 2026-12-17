"""Starter ThoughtWeb seed demonstrating continuous semantic zoom and cross-links."""

from __future__ import annotations

from src.domain import BranchColor, Position, ThoughtTitle, ThoughtWeb


def create_seed_thought_web() -> ThoughtWeb:
    web = ThoughtWeb()

    # Root 1: Projects
    projects = web.add_root(
        title=ThoughtTitle("Projects"),
        position=Position(-320, -40),
        color=BranchColor("#7aa2f7"),
        note="Active things I am building and shaping.",
    )
    tw = web.sprout_child(
        projects.id,
        ThoughtTitle("Thought Web"),
        note="Personal zoomable space for organizing thoughts across scales.",
    )
    zoom = web.sprout_child(
        tw.id,
        ThoughtTitle("Semantic Zoom"),
        note="Zoom out for the big picture; zoom in to uncover nested details.",
    )
    web.sprout_child(
        zoom.id,
        ThoughtTitle("Smooth Fade"),
        note="Deeper nodes fade in smoothly as they become readable on screen.",
    )
    web.sprout_child(
        zoom.id,
        ThoughtTitle("Trackpad Gestures"),
        note="Pinch to zoom and two-finger drag to pan naturally on Mac.",
    )
    ddd = web.sprout_child(
        tw.id,
        ThoughtTitle("DDD Core"),
        note="Pure domain aggregate enforcing clean nesting and linking rules.",
    )
    ai_idea = web.sprout_child(
        tw.id,
        ThoughtTitle("AI Expansion (Later)"),
        note="Ask an AI how to expand a single detail using its full ancestor context.",
    )

    # Root 2: Learning & Craft
    learning = web.add_root(
        title=ThoughtTitle("Learning"),
        position=Position(320, -140),
        color=BranchColor("#9ece6a"),
        note="Topics, books, and mental models worth exploring deeply.",
    )
    arch = web.sprout_child(
        learning.id,
        ThoughtTitle("Software Design"),
        note="Clean boundaries between domain logic and UI.",
    )
    web.sprout_child(
        arch.id,
        ThoughtTitle("Ubiquitous Language"),
        note="Code vocabulary mirrors how I actually think about the problem.",
    )
    web.sprout_child(
        learning.id,
        ThoughtTitle("Spatial Interfaces"),
        note="How spatial memory helps us organize complex ideas effortlessly.",
    )

    # Root 3: Sparks
    sparks = web.add_root(
        title=ThoughtTitle("Sparks"),
        position=Position(80, 320),
        color=BranchColor("#bb9af7"),
        note="Loose ideas waiting to connect to a bigger project. Double-click empty space to drop new roots.",
    )
    web.sprout_child(
        sparks.id,
        ThoughtTitle("Keyboard Flow"),
        note="Tab to sprout a child, L to cross-link, Cmd+K to jump anywhere.",
    )

    # Cross-links across branches
    web.toggle_cross_link(ddd.id, arch.id, label="applied in")
    web.toggle_cross_link(ai_idea.id, sparks.id, label="future")

    return web
