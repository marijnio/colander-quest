#!/usr/bin/env python3
"""Shared loader, locale discovery, and merge helpers for colander-quest."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    """Load and parse a UTF-8 JSON file."""
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_config(repo_root: Path, config_rel: str) -> dict[str, Any]:
    """Load config.json relative to the repository root."""
    config_path = (repo_root / config_rel).resolve()
    return load_json(config_path)


def get_paths(repo_root: Path, config: dict[str, Any]) -> dict[str, Path]:
    """Resolve repository paths defined in config.json."""
    return {
        "graph_path": repo_root / config.get("graph_file", "story/graph.json"),
        "locales_dir": repo_root / config.get("locales_dir", "story/locales"),
        "css_path": repo_root / config.get("css_file", "styles/koreader.css"),
        "images_dir": repo_root / config.get("images_dir", "assets/images"),
        "output_dir": repo_root / config.get("output_dir", "dist"),
    }


def discover_locales(locales_dir: Path) -> list[str]:
    """Return sorted language codes discovered from <locales_dir>/*.json."""
    if not locales_dir.is_dir():
        return []
    return sorted(p.stem for p in locales_dir.glob("*.json") if p.is_file())


def resolve_target_languages(locales_dir: Path, lang_arg: str | None) -> list[str]:
    """Resolve --lang argument ('all'/None or a specific code) into locale codes."""
    if lang_arg is None or lang_arg.lower() == "all":
        langs = discover_locales(locales_dir)
        if not langs:
            raise ValueError(f"No locale JSON files found in {locales_dir}.")
        return langs

    candidate = locales_dir / f"{lang_arg}.json"
    if not candidate.is_file():
        available = ", ".join(discover_locales(locales_dir)) or "(none)"
        raise FileNotFoundError(
            f"Locale file not found for language '{lang_arg}': {candidate} "
            f"(available: {available})"
        )
    return [lang_arg]


def load_graph(graph_path: Path) -> dict[str, Any]:
    """Load the language-agnostic story graph."""
    return load_json(graph_path)


def load_locale(locales_dir: Path, lang: str) -> dict[str, Any]:
    """Load a specific locale JSON file."""
    return load_json(locales_dir / f"{lang}.json")


def resolve_cover_path(images_dir: Path, lang: str) -> tuple[Path | None, str]:
    """Resolve per-locale cover override (cover_<lang>.png) with fallback to cover.png."""
    locale_cover = images_dir / f"cover_{lang}.png"
    if locale_cover.is_file():
        return locale_cover, f"cover_{lang}.png (locale override)"

    default_cover = images_dir / "cover.png"
    if default_cover.is_file():
        note = "default" if lang == "en" else "shared fallback"
        return default_cover, f"cover.png ({note})"

    return None, "none"


def merge_story(graph: dict[str, Any], locale: dict[str, Any]) -> dict[str, Any]:
    """Combine language-agnostic graph topology with a locale into a renderable story."""
    locale_badges: dict[str, str] = locale["badges"]
    locale_scenes: dict[str, dict[str, Any]] = locale["scenes"]

    merged_scenes: list[dict[str, Any]] = []
    for g_scene in graph["scenes"]:
        sid = g_scene["id"]
        l_scene = locale_scenes[sid]

        g_image = g_scene.get("image")
        merged_image: dict[str, str] | None = None
        if g_image is not None:
            merged_image = {
                "filename": g_image["filename"],
                "prompt": g_image["prompt"],
                "alt": l_scene["image_alt"],
            }

        merged_choices: list[dict[str, str]] = []
        for g_choice in g_scene["choices"]:
            cid = g_choice["id"]
            badge_id = g_choice["badge_id"]
            merged_choices.append(
                {
                    "id": cid,
                    "badge_id": badge_id,
                    "badge": locale_badges[badge_id],
                    "label": l_scene["choices"][cid],
                    "target": g_choice["target"],
                    "stoic_tag": g_choice["stoic_tag"],
                }
            )

        merged_scene: dict[str, Any] = {
            "id": sid,
            "act": g_scene["act"],
            "node_type": g_scene["node_type"],
            "stoic_pillar": g_scene["stoic_pillar"],
            "external_event": g_scene["external_event"],
            "title": l_scene["title"],
            "paragraphs": l_scene["paragraphs"],
            "co_read_whisper": l_scene["co_read_whisper"],
            "image": merged_image,
            "choices": merged_choices,
            "is_ending": g_scene["is_ending"],
        }
        if g_scene["is_ending"]:
            merged_scene["ending_type"] = g_scene["ending_type"]
        merged_scenes.append(merged_scene)

    return {
        "language": locale["language"],
        "language_name": locale["language_name"],
        "version": graph["version"],
        "book_id": graph["book_id"],
        "start_scene": graph["start_scene"],
        "metadata": locale["metadata"],
        "badges": locale_badges,
        "ui": locale["ui"],
        "scenes": merged_scenes,
    }
