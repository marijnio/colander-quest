#!/usr/bin/env python3
"""Validate story/graph.json and per-language story/locales/<lang>.json files."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, deque
from pathlib import Path
from typing import Any

# Ensure sibling imports work regardless of the caller's working directory.
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from story_loader import (  # noqa: E402
    get_paths,
    load_config,
    load_json,
    resolve_cover_path,
    resolve_target_languages,
)

REQUIRED_GRAPH_KEYS = {
    "schema_version",
    "version",
    "book_id",
    "start_scene",
    "art_bible",
    "badges",
    "scenes",
}

REQUIRED_ART_BIBLE_KEYS = {
    "style",
    "aspect_ratio",
    "hero_design",
    "sidekick_design",
    "dual_reality_rule",
}

REQUIRED_SCENE_KEYS = {
    "id",
    "act",
    "node_type",
    "stoic_pillar",
    "external_event",
    "has_whisper",
    "image",
    "choices",
    "is_ending",
}

ALLOWED_NODE_TYPES = {
    "intro",
    "impulse_vs_pause",
    "reset",
    "virtue_lens",
    "zoom_out",
    "climax",
    "ending",
}

ALLOWED_BADGE_CATEGORIES = {"virtue", "impulse", "system"}
REQUIRED_SYSTEM_BADGES = {"reset", "try_again", "play_again", "start_adventure"}
ALLOWED_ENDING_TYPES = {"victory", "incomplete"}

REQUIRED_METADATA_KEYS = {
    "title",
    "subtitle",
    "author",
    "hero_name",
    "sidekick_name",
    "sidekick_type",
    "description",
}

REQUIRED_UI_KEYS = {
    "toc_heading",
    "toc_title",
    "toc_grownups",
    "toc_start",
    "title_crest",
    "cast_prefix",
    "cast_conjunction",
    "start_cta",
    "grownups_link",
    "edition_meta",
    "ending_kicker_victory",
    "ending_kicker_incomplete",
    "whisper_label",
    "turn_page_choices",
    "turn_page_ending",
    "choices_title_suffix",
    "choices_heading",
    "choices_heading_incomplete",
    "choices_heading_victory",
    "grownups",
}

REQUIRED_GROWNUPS_KEYS = {
    "heading",
    "intro",
    "tips_heading",
    "tips",
    "how_to_read_lead",
    "how_to_read_body",
    "start_cta",
    "back_to_title",
}

# Detect common 4-byte/color Unicode emoji ranges so monochrome E-Ink fonts never show
# missing glyph boxes and Kindle KFX hyphenation/pagination never trips on surrogate pairs.
EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F1E6-\U0001F1FF"
    "]",
    flags=re.UNICODE,
)

SCENE_ID_LEAK_RE = re.compile(r"\bscene_\d+[a-z0-9_]*\b", flags=re.IGNORECASE)


def count_words(paragraphs: list[str]) -> int:
    """Count prose words across all paragraphs of a scene."""
    return sum(len(p.split()) for p in paragraphs)


def is_non_empty_str(value: Any) -> bool:
    """Return True if value is a string containing non-whitespace characters."""
    return isinstance(value, str) and bool(value.strip())


def scan_reader_text(
    text: str, label: str, errors: list[str]
) -> None:
    """Ensure reader-visible text contains no color emojis or leaked scene IDs."""
    if EMOJI_RE.search(text):
        errors.append(
            f"{label} contains a color emoji in reader-visible text (unsupported on monochrome E-Ink fonts and unsafe for Kindle KFX)."
        )
    if SCENE_ID_LEAK_RE.search(text):
        errors.append(
            f"{label} leaks an internal scene ID in reader-visible text: {text!r}"
        )


def validate_graph_structure(
    graph: Any, images_dir: Path
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], set[str], list[str], list[str]]:
    """Validate language-agnostic story/graph.json structure and Stoic mechanics."""
    errors: list[str] = []
    warnings: list[str] = []
    scene_by_id: dict[str, dict[str, Any]] = {}
    virtue_badge_ids: set[str] = set()

    if not isinstance(graph, dict):
        return {}, {}, set(), ["Top-level graph.json must be a JSON object."], []

    missing_top = REQUIRED_GRAPH_KEYS - set(graph.keys())
    if missing_top:
        errors.append(f"Graph missing required top-level keys: {sorted(missing_top)}")

    if not is_non_empty_str(graph.get("version")):
        errors.append("Graph 'version' must be a non-empty string.")
    if not is_non_empty_str(graph.get("book_id")):
        errors.append("Graph 'book_id' must be a non-empty string.")

    start_scene = graph.get("start_scene")
    if not is_non_empty_str(start_scene):
        errors.append("Graph 'start_scene' must be a non-empty string.")

    # art_bible
    art_bible = graph.get("art_bible")
    if not isinstance(art_bible, dict):
        errors.append("Graph missing or invalid top-level 'art_bible' object.")
    else:
        missing_art = REQUIRED_ART_BIBLE_KEYS - set(art_bible.keys())
        if missing_art:
            errors.append(f"Graph missing art_bible keys: {sorted(missing_art)}")

    # badges registry
    badges = graph.get("badges")
    badge_ids: set[str] = set()
    if not isinstance(badges, dict) or not badges:
        errors.append("Graph 'badges' must be a non-empty object.")
        badges = {}
    else:
        for bid, meta in badges.items():
            if not is_non_empty_str(bid):
                errors.append(f"Graph has invalid badge ID: {bid!r}.")
                continue
            if not isinstance(meta, dict):
                errors.append(f"Graph badge '{bid}' metadata must be an object.")
                continue
            category = meta.get("category")
            if category not in ALLOWED_BADGE_CATEGORIES:
                errors.append(
                    f"Graph badge '{bid}' has invalid category {category!r} "
                    f"(expected one of {sorted(ALLOWED_BADGE_CATEGORIES)})."
                )
            elif category == "virtue":
                virtue_badge_ids.add(bid)
            badge_ids.add(bid)

        if len(virtue_badge_ids) < 4:
            errors.append(
                f"Graph must define at least 4 'virtue' badges; found {len(virtue_badge_ids)}."
            )
        missing_sys = REQUIRED_SYSTEM_BADGES - badge_ids
        if missing_sys:
            errors.append(f"Graph missing required system badges: {sorted(missing_sys)}")

    # scenes
    scenes = graph.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        errors.append("Graph top-level 'scenes' must be a non-empty array.")
        scenes = []

    badge_counts: Counter[str] = Counter()
    present_images: list[str] = []
    pending_images: list[str] = []
    text_only_scenes: list[str] = []
    whisper_scenes: list[str] = []

    for idx, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            errors.append(f"Graph scene at index {idx} is not an object.")
            continue

        sid = scene.get("id", f"<index {idx}>")
        missing_keys = REQUIRED_SCENE_KEYS - set(scene.keys())
        if missing_keys:
            errors.append(
                f"Graph scene '{sid}' missing required keys: {sorted(missing_keys)}"
            )
            continue

        if not is_non_empty_str(sid):
            errors.append(f"Graph scene at index {idx} has an invalid 'id'.")
            continue

        if sid in scene_by_id:
            errors.append(f"Duplicate scene id in graph: '{sid}'.")
            continue
        scene_by_id[sid] = scene

        if scene["act"] not in {1, 2, 3, 4}:
            errors.append(
                f"Graph scene '{sid}' has invalid act: {scene['act']!r} (expected 1-4)."
            )

        if scene["node_type"] not in ALLOWED_NODE_TYPES:
            errors.append(
                f"Graph scene '{sid}' has invalid node_type: {scene['node_type']!r}."
            )

        if not isinstance(scene["is_ending"], bool):
            errors.append(f"Graph scene '{sid}' 'is_ending' must be a boolean.")

        if scene["is_ending"] and scene["node_type"] != "ending":
            errors.append(
                f"Graph scene '{sid}' has is_ending=true but node_type={scene['node_type']!r}."
            )
        if not scene["is_ending"] and scene["node_type"] == "ending":
            errors.append(
                f"Graph scene '{sid}' has node_type='ending' but is_ending=false."
            )

        if scene["is_ending"]:
            ending_type = scene.get("ending_type")
            if ending_type not in ALLOWED_ENDING_TYPES:
                errors.append(
                    f"Ending scene '{sid}' must define 'ending_type' in "
                    f"{sorted(ALLOWED_ENDING_TYPES)}, got {ending_type!r}."
                )
        elif "ending_type" in scene and scene.get("ending_type") is not None:
            errors.append(
                f"Non-ending scene '{sid}' should not define 'ending_type'."
            )

        if not isinstance(scene["has_whisper"], bool):
            errors.append(f"Graph scene '{sid}' 'has_whisper' must be a boolean.")
        elif scene["has_whisper"]:
            whisper_scenes.append(sid)

        img = scene["image"]
        if img is None:
            text_only_scenes.append(sid)
        elif not isinstance(img, dict) or not all(
            is_non_empty_str(img.get(k)) for k in ("filename", "prompt")
        ):
            errors.append(
                f"Graph scene '{sid}' image must be null or an object with non-empty "
                "'filename' and 'prompt'."
            )
        else:
            img_file = images_dir / img["filename"]
            if img_file.is_file():
                present_images.append(img["filename"])
            else:
                pending_images.append(img["filename"])

        choices = scene["choices"]
        if not isinstance(choices, list):
            errors.append(f"Graph scene '{sid}' 'choices' must be an array.")
            choices = []

        if not scene["is_ending"] and len(choices) < 1:
            errors.append(f"Non-ending scene '{sid}' must have at least 1 choice.")

        seen_choice_ids: set[str] = set()
        for c_idx, choice in enumerate(choices):
            if not isinstance(choice, dict):
                errors.append(f"Graph scene '{sid}' choice #{c_idx} is not an object.")
                continue
            for key in ("id", "badge_id", "target", "stoic_tag"):
                if not is_non_empty_str(choice.get(key)):
                    errors.append(
                        f"Graph scene '{sid}' choice #{c_idx} missing or invalid '{key}'."
                    )
            cid = choice.get("id", "")
            if cid:
                if cid in seen_choice_ids:
                    errors.append(
                        f"Graph scene '{sid}' has duplicate choice id '{cid}'."
                    )
                seen_choice_ids.add(cid)

            bid = choice.get("badge_id", "")
            if bid and bid not in badge_ids:
                errors.append(
                    f"Graph scene '{sid}' choice '{cid or c_idx}' references unknown "
                    f"badge_id {bid!r}."
                )
            elif bid:
                badge_counts[bid] += 1

    # Targets & reachability
    if is_non_empty_str(start_scene) and start_scene not in scene_by_id:
        errors.append(f"Graph start_scene '{start_scene}' is missing from scenes.")

    endings = [sid for sid, sc in scene_by_id.items() if sc.get("is_ending")]
    if not endings:
        errors.append("Story graph must contain at least one ending scene.")

    reverse_adj: dict[str, set[str]] = {sid: set() for sid in scene_by_id}
    for sid, scene in scene_by_id.items():
        choices = scene.get("choices", [])
        seen_targets: set[str] = set()
        for choice in choices:
            target = choice.get("target")
            if target not in scene_by_id:
                errors.append(
                    f"Graph scene '{sid}' has broken target link: '{target}'."
                )
            else:
                reverse_adj[target].add(sid)
                if target in seen_targets:
                    warnings.append(
                        f"Graph scene '{sid}' has multiple choices pointing to '{target}'."
                    )
                seen_targets.add(target)

        if scene.get("is_ending") and start_scene in scene_by_id:
            if not any(c.get("target") == start_scene for c in choices):
                errors.append(
                    f"Ending scene '{sid}' must include a choice linking back to '{start_scene}'."
                )

    reachable: set[str] = set()
    if start_scene in scene_by_id:
        queue: deque[str] = deque([start_scene])
        reachable.add(start_scene)
        while queue:
            curr = queue.popleft()
            for choice in scene_by_id[curr].get("choices", []):
                nxt = choice.get("target")
                if nxt in scene_by_id and nxt not in reachable:
                    reachable.add(nxt)
                    queue.append(nxt)

    orphaned = sorted(set(scene_by_id.keys()) - reachable)
    if orphaned:
        errors.append(f"Unreachable/orphaned scenes from '{start_scene}': {orphaned}")

    can_reach_ending: set[str] = set(endings)
    rev_queue: deque[str] = deque(endings)
    while rev_queue:
        curr = rev_queue.popleft()
        for parent in reverse_adj.get(curr, set()):
            if parent not in can_reach_ending:
                can_reach_ending.add(parent)
                rev_queue.append(parent)

    trapped = sorted(set(scene_by_id.keys()) - can_reach_ending)
    if trapped:
        errors.append(f"Scenes that cannot reach any ending (trap nodes): {trapped}")

    # Stoic integrity
    victory_endings = [
        sid for sid in endings if scene_by_id[sid].get("ending_type") == "victory"
    ]
    incomplete_endings = [
        sid for sid in endings if scene_by_id[sid].get("ending_type") == "incomplete"
    ]
    if not victory_endings:
        errors.append("Story graph must include at least one 'victory' ending.")
    if not incomplete_endings:
        errors.append("Story graph must include at least one 'incomplete' ending.")

    can_reach_victory: set[str] = set(victory_endings)
    vic_queue: deque[str] = deque(victory_endings)
    while vic_queue:
        curr = vic_queue.popleft()
        for parent in reverse_adj.get(curr, set()):
            if parent not in can_reach_victory:
                can_reach_victory.add(parent)
                vic_queue.append(parent)

    missing_virtues = sorted(
        bid for bid in virtue_badge_ids if badge_counts[bid] == 0
    )
    if missing_virtues:
        errors.append(
            f"Unused virtue badge_ids in story graph: {missing_virtues}"
        )

    def is_impulse_choice(choice: dict[str, Any]) -> bool:
        return str(choice.get("stoic_tag", "")).startswith("impulse_")

    impulse_pause_nodes = [
        sid
        for sid, sc in scene_by_id.items()
        if sc.get("node_type") == "impulse_vs_pause"
    ]
    if not impulse_pause_nodes:
        errors.append("Story graph must include at least one 'impulse_vs_pause' node.")

    for sid in impulse_pause_nodes:
        choices = scene_by_id[sid].get("choices", [])
        impulse_choices = [c for c in choices if is_impulse_choice(c)]
        calm_choices = [c for c in choices if not is_impulse_choice(c)]
        if not impulse_choices:
            errors.append(
                f"Scene '{sid}' is 'impulse_vs_pause' but has no 'impulse_*' choice."
            )
        if not calm_choices:
            errors.append(
                f"Scene '{sid}' is 'impulse_vs_pause' but has no pause/virtue choice."
            )
        for ic in impulse_choices:
            target = ic.get("target")
            target_scene = scene_by_id.get(target)
            if target_scene and target_scene.get("node_type") != "reset":
                errors.append(
                    f"First-time impulse choice in '{sid}' should route to a 'reset' node, "
                    f"got '{target}' ({target_scene.get('node_type')!r})."
                )

    reset_node_ids = [
        sid for sid, sc in scene_by_id.items() if sc.get("node_type") == "reset"
    ]
    for sid in reset_node_ids:
        choices = scene_by_id[sid].get("choices", [])
        has_victory_recovery = any(
            c.get("badge_id") == "reset" and c.get("target") in can_reach_victory
            for c in choices
        )
        if not has_victory_recovery:
            errors.append(
                f"Reset node '{sid}' must include a 'reset' badge_id choice that can reach "
                "a victory ending."
            )

    for sid, scene in scene_by_id.items():
        for choice in scene.get("choices", []):
            if is_impulse_choice(choice):
                target = choice.get("target")
                target_scene = scene_by_id.get(target)
                if not target_scene:
                    continue
                if (
                    target_scene.get("is_ending")
                    and target_scene.get("ending_type") == "victory"
                ):
                    errors.append(
                        f"Impulse choice in '{sid}' routes to victory ending '{target}' "
                        "(should never reward impulse with victory)."
                    )
                if target not in can_reach_ending:
                    errors.append(
                        f"Impulse choice in '{sid}' targets '{target}', which cannot reach any ending."
                    )

    if len(whisper_scenes) != 4:
        warnings.append(
            f"Expected exactly 4 has_whisper=true scenes; found {len(whisper_scenes)} ({whisper_scenes})."
        )

    stats = {
        "total_scenes": len(scene_by_id),
        "reachable": len(reachable),
        "victory_endings": len(victory_endings),
        "incomplete_endings": len(incomplete_endings),
        "reset_nodes": len(reset_node_ids),
        "whisper_scenes": whisper_scenes,
        "badge_counts": badge_counts,
        "virtue_badge_ids": sorted(virtue_badge_ids),
        "present_images": len(present_images),
        "pending_images": len(pending_images),
        "text_only_scenes": len(text_only_scenes),
    }
    return stats, scene_by_id, badge_ids, errors, warnings


def validate_locale(
    lang: str,
    locale_path: Path,
    graph: dict[str, Any],
    scene_by_id: dict[str, dict[str, Any]],
    graph_badge_ids: set[str],
    images_dir: Path,
) -> tuple[dict[str, Any], list[str], list[str]]:
    """Validate one locale JSON file for complete parity, placeholders, emojis, and word counts."""
    errors: list[str] = []
    warnings: list[str] = []

    try:
        locale = load_json(locale_path)
    except json.JSONDecodeError as exc:
        return {}, [f"[{lang}] Invalid JSON in {locale_path}: {exc}"], []

    if not isinstance(locale, dict):
        return {}, [f"[{lang}] Locale file must be a JSON object."], []

    if locale.get("language") != lang:
        errors.append(
            f"[{lang}] Locale 'language' field ({locale.get('language')!r}) must match filename stem '{lang}'."
        )
    if not is_non_empty_str(locale.get("language_name")):
        errors.append(f"[{lang}] Missing or invalid 'language_name'.")

    # Metadata
    metadata = locale.get("metadata")
    if not isinstance(metadata, dict):
        errors.append(f"[{lang}] Missing or invalid 'metadata' object.")
        metadata = {}
    else:
        missing_meta = REQUIRED_METADATA_KEYS - set(metadata.keys())
        if missing_meta:
            errors.append(f"[{lang}] Missing metadata keys: {sorted(missing_meta)}")
        for k in REQUIRED_METADATA_KEYS:
            val = metadata.get(k)
            if k in metadata and not is_non_empty_str(val):
                errors.append(f"[{lang}] Metadata '{k}' must be a non-empty string.")
            elif isinstance(val, str):
                scan_reader_text(val, f"[{lang}] metadata.{k}", errors)
        if is_non_empty_str(metadata.get("description")):
            try:
                formatted_desc = metadata["description"].format(**metadata)
                scan_reader_text(formatted_desc, f"[{lang}] metadata.description(formatted)", errors)
            except (KeyError, ValueError, IndexError) as exc:
                errors.append(
                    f"[{lang}] metadata.description failed template formatting: {exc}"
                )

    # Badges parity
    l_badges = locale.get("badges")
    if not isinstance(l_badges, dict):
        errors.append(f"[{lang}] Missing or invalid 'badges' object.")
    else:
        l_badge_keys = set(l_badges.keys())
        missing_badges = sorted(graph_badge_ids - l_badge_keys)
        extra_badges = sorted(l_badge_keys - graph_badge_ids)
        if missing_badges:
            errors.append(f"[{lang}] Missing badge translations: {missing_badges}")
        if extra_badges:
            errors.append(f"[{lang}] Extra unknown badge translations: {extra_badges}")
        for bid, text in l_badges.items():
            if not is_non_empty_str(text):
                errors.append(f"[{lang}] Badge '{bid}' must be a non-empty string.")
            else:
                scan_reader_text(text, f"[{lang}] badges.{bid}", errors)

    # UI & Grown-Ups page
    ui = locale.get("ui")
    if not isinstance(ui, dict):
        errors.append(f"[{lang}] Missing or invalid 'ui' object.")
    else:
        missing_ui = REQUIRED_UI_KEYS - set(ui.keys())
        if missing_ui:
            errors.append(f"[{lang}] Missing ui keys: {sorted(missing_ui)}")
        for k in REQUIRED_UI_KEYS - {"grownups"}:
            val = ui.get(k)
            if k in ui and not is_non_empty_str(val):
                errors.append(f"[{lang}] ui.{k} must be a non-empty string.")
            elif isinstance(val, str):
                scan_reader_text(val, f"[{lang}] ui.{k}", errors)

        if is_non_empty_str(ui.get("edition_meta")):
            try:
                formatted_meta = ui["edition_meta"].format(
                    version=graph.get("version", "0.0.0")
                )
                scan_reader_text(formatted_meta, f"[{lang}] ui.edition_meta(formatted)", errors)
            except (KeyError, ValueError, IndexError) as exc:
                errors.append(f"[{lang}] ui.edition_meta failed formatting: {exc}")

        if is_non_empty_str(ui.get("choices_heading")):
            try:
                formatted_heading = ui["choices_heading"].format(
                    hero=metadata.get("hero_name", "")
                )
                scan_reader_text(
                    formatted_heading,
                    f"[{lang}] ui.choices_heading(formatted)",
                    errors,
                )
            except (KeyError, ValueError, IndexError) as exc:
                errors.append(f"[{lang}] ui.choices_heading failed formatting: {exc}")

        grownups = ui.get("grownups")
        if not isinstance(grownups, dict):
            errors.append(f"[{lang}] Missing or invalid 'ui.grownups' object.")
        else:
            missing_gu = REQUIRED_GROWNUPS_KEYS - set(grownups.keys())
            if missing_gu:
                errors.append(f"[{lang}] Missing ui.grownups keys: {sorted(missing_gu)}")
            for k in REQUIRED_GROWNUPS_KEYS - {"tips"}:
                val = grownups.get(k)
                if k in grownups and not is_non_empty_str(val):
                    errors.append(f"[{lang}] ui.grownups.{k} must be a non-empty string.")
                elif isinstance(val, str):
                    scan_reader_text(val, f"[{lang}] ui.grownups.{k}", errors)

            if is_non_empty_str(grownups.get("intro")):
                try:
                    grownups["intro"].format(title=metadata.get("title", ""))
                except (KeyError, ValueError, IndexError) as exc:
                    errors.append(f"[{lang}] ui.grownups.intro failed formatting: {exc}")
            if is_non_empty_str(grownups.get("how_to_read_body")):
                try:
                    grownups["how_to_read_body"].format(hero=metadata.get("hero_name", ""))
                except (KeyError, ValueError, IndexError) as exc:
                    errors.append(
                        f"[{lang}] ui.grownups.how_to_read_body failed formatting: {exc}"
                    )

            tips = grownups.get("tips")
            if not isinstance(tips, list) or not tips:
                errors.append(f"[{lang}] ui.grownups.tips must be a non-empty list.")
            else:
                for t_idx, tip in enumerate(tips):
                    if not isinstance(tip, dict) or not all(
                        is_non_empty_str(tip.get(tk)) for tk in ("lead", "body")
                    ):
                        errors.append(
                            f"[{lang}] ui.grownups.tips[{t_idx}] must have non-empty 'lead' and 'body'."
                        )
                    else:
                        scan_reader_text(
                            tip["lead"], f"[{lang}] ui.grownups.tips[{t_idx}].lead", errors
                        )
                        scan_reader_text(
                            tip["body"], f"[{lang}] ui.grownups.tips[{t_idx}].body", errors
                        )

    # Scenes parity
    l_scenes = locale.get("scenes")
    word_counts: dict[str, int] = {}
    whisper_count = 0

    if not isinstance(l_scenes, dict):
        errors.append(f"[{lang}] Missing or invalid 'scenes' object.")
    else:
        g_scene_ids = set(scene_by_id.keys())
        l_scene_ids = set(l_scenes.keys())
        missing_scenes = sorted(g_scene_ids - l_scene_ids)
        extra_scenes = sorted(l_scene_ids - g_scene_ids)
        if missing_scenes:
            errors.append(f"[{lang}] Missing scene translations: {missing_scenes}")
        if extra_scenes:
            errors.append(f"[{lang}] Extra unknown scene translations: {extra_scenes}")

        for sid in sorted(g_scene_ids & l_scene_ids):
            g_sc = scene_by_id[sid]
            l_sc = l_scenes[sid]
            if not isinstance(l_sc, dict):
                errors.append(f"[{lang}] Scene '{sid}' must be an object.")
                continue

            title = l_sc.get("title")
            if not is_non_empty_str(title):
                errors.append(f"[{lang}] Scene '{sid}' missing or invalid 'title'.")
            else:
                scan_reader_text(title, f"[{lang}] scene '{sid}' title", errors)

            paragraphs = l_sc.get("paragraphs")
            if (
                not isinstance(paragraphs, list)
                or not paragraphs
                or not all(is_non_empty_str(p) for p in paragraphs)
            ):
                errors.append(
                    f"[{lang}] Scene '{sid}' must have a non-empty list of paragraph strings."
                )
            else:
                wc = count_words(paragraphs)
                word_counts[sid] = wc
                if wc > 110:
                    warnings.append(
                        f"[{lang}] Scene '{sid}' ({title}) has {wc} words (exceeds 110-word single-screen story limit)."
                    )
                elif wc < 65:
                    warnings.append(
                        f"[{lang}] Scene '{sid}' ({title}) has {wc} words (below 65-word target range)."
                    )
                for p_idx, p in enumerate(paragraphs):
                    scan_reader_text(p, f"[{lang}] scene '{sid}' paragraph {p_idx}", errors)

            whisper = l_sc.get("co_read_whisper")
            if g_sc["has_whisper"]:
                if not is_non_empty_str(whisper):
                    errors.append(
                        f"[{lang}] Scene '{sid}' expects a non-empty 'co_read_whisper' (has_whisper=true)."
                    )
                else:
                    whisper_count += 1
                    scan_reader_text(whisper, f"[{lang}] scene '{sid}' co_read_whisper", errors)
            elif whisper is not None:
                errors.append(
                    f"[{lang}] Scene '{sid}' must have co_read_whisper=null (has_whisper=false)."
                )

            image_alt = l_sc.get("image_alt")
            if g_sc["image"] is not None:
                if not is_non_empty_str(image_alt):
                    errors.append(
                        f"[{lang}] Scene '{sid}' expects a non-empty 'image_alt' (scene has image)."
                    )
                else:
                    scan_reader_text(image_alt, f"[{lang}] scene '{sid}' image_alt", errors)
            elif image_alt is not None:
                errors.append(
                    f"[{lang}] Scene '{sid}' must have image_alt=null (scene is text-only)."
                )

            g_choice_ids = {c["id"] for c in g_sc["choices"]}
            l_choices = l_sc.get("choices")
            if not isinstance(l_choices, dict):
                errors.append(f"[{lang}] Scene '{sid}' 'choices' must be an object keyed by choice ID.")
            else:
                l_choice_ids = set(l_choices.keys())
                missing_c = sorted(g_choice_ids - l_choice_ids)
                extra_c = sorted(l_choice_ids - g_choice_ids)
                if missing_c:
                    errors.append(f"[{lang}] Scene '{sid}' missing choice translations: {missing_c}")
                if extra_c:
                    errors.append(f"[{lang}] Scene '{sid}' extra choice translations: {extra_c}")
                for cid, label in l_choices.items():
                    if not is_non_empty_str(label):
                        errors.append(
                            f"[{lang}] Scene '{sid}' choice '{cid}' must be a non-empty string."
                        )
                    else:
                        scan_reader_text(label, f"[{lang}] scene '{sid}' choice '{cid}'", errors)

    _, cover_status = resolve_cover_path(images_dir, lang)
    avg_words = (sum(word_counts.values()) / len(word_counts)) if word_counts else 0.0
    min_wc = min(word_counts.items(), key=lambda x: x[1]) if word_counts else ("-", 0)
    max_wc = max(word_counts.items(), key=lambda x: x[1]) if word_counts else ("-", 0)

    stats = {
        "language": lang,
        "language_name": locale.get("language_name", lang),
        "title": metadata.get("title", ""),
        "avg_words": avg_words,
        "min_wc": min_wc,
        "max_wc": max_wc,
        "whisper_count": whisper_count,
        "cover_status": cover_status,
    }
    return stats, errors, warnings


def validate_all(repo_root: Path, config_rel: str, lang_arg: str) -> int:
    """Run graph + locale validation checks and return exit status (0 = pass, 1 = fail)."""
    config = load_config(repo_root, config_rel)
    paths = get_paths(repo_root, config)
    graph_path = paths["graph_path"]
    locales_dir = paths["locales_dir"]
    images_dir = paths["images_dir"]

    if not graph_path.is_file():
        print(f"ERROR: Story graph not found: {graph_path}", file=sys.stderr)
        return 1

    try:
        graph = load_json(graph_path)
    except json.JSONDecodeError as exc:
        print(f"ERROR: Invalid JSON in {graph_path}: {exc}", file=sys.stderr)
        return 1

    g_stats, scene_by_id, graph_badge_ids, all_errors, all_warnings = (
        validate_graph_structure(graph, images_dir)
    )

    try:
        target_langs = resolve_target_languages(locales_dir, lang_arg)
    except (ValueError, FileNotFoundError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    locale_stats: list[dict[str, Any]] = []
    for lang in target_langs:
        l_stats, l_errors, l_warnings = validate_locale(
            lang=lang,
            locale_path=locales_dir / f"{lang}.json",
            graph=graph,
            scene_by_id=scene_by_id,
            graph_badge_ids=graph_badge_ids,
            images_dir=images_dir,
        )
        if l_stats:
            locale_stats.append(l_stats)
        all_errors.extend(l_errors)
        all_warnings.extend(l_warnings)

    print("=== Multi-Language Story Validation Summary ===")
    print(f"Graph file       : {graph_path}")
    print(f"Version          : {graph.get('version', '?')} (book_id={graph.get('book_id', '?')})")
    if g_stats:
        print(
            f"Total scenes     : {g_stats['total_scenes']} "
            f"(reachable: {g_stats['reachable']}/{g_stats['total_scenes']})"
        )
        print(
            f"Endings          : {g_stats['victory_endings']} victory, "
            f"{g_stats['incomplete_endings']} incomplete | {g_stats['reset_nodes']} reset nodes"
        )
        print(
            f"Co-Read Whispers : {len(g_stats['whisper_scenes'])} "
            f"({', '.join(g_stats['whisper_scenes'])})"
        )
        print(
            "Virtue badges    : "
            + ", ".join(
                f"{bid}={g_stats['badge_counts'][bid]}"
                for bid in g_stats["virtue_badge_ids"]
            )
        )
        print(
            f"Scene images     : {g_stats['present_images']} present, "
            f"{g_stats['pending_images']} pending ({g_stats['text_only_scenes']} intentional text-only)"
        )

    print(f"\nValidated locales ({len(target_langs)}):")
    for ls in locale_stats:
        print(
            f"  - [{ls['language']}] {ls['language_name']} — \"{ls['title']}\"\n"
            f"      Word count/scene : avg {ls['avg_words']:.1f} | "
            f"min {ls['min_wc'][1]} ({ls['min_wc'][0]}) | "
            f"max {ls['max_wc'][1]} ({ls['max_wc'][0]})\n"
            f"      Whispers         : {ls['whisper_count']} | Cover: {ls['cover_status']}"
        )

    if all_warnings:
        print("\nWarnings:")
        for w in all_warnings:
            print(f"  [WARN] {w}")

    if all_errors:
        print("\nErrors:", file=sys.stderr)
        for e in all_errors:
            print(f"  [FAIL] {e}", file=sys.stderr)
        return 1

    print("\nValidation PASSED with 0 errors and 0 warnings." if not all_warnings else f"\nValidation PASSED with 0 errors ({len(all_warnings)} warning(s)).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate story/graph.json and story/locales/<lang>.json files."
    )
    parser.add_argument(
        "--config",
        default="config.json",
        help="Path to config.json relative to repository root (default: config.json).",
    )
    parser.add_argument(
        "--lang",
        default="all",
        help="Language code to validate (e.g. 'nl'), or 'all' (default: all).",
    )
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parent.parent
    config_path = (repo_root / args.config).resolve()
    if not config_path.is_file():
        print(f"ERROR: Config file not found: {config_path}", file=sys.stderr)
        return 1
    return validate_all(repo_root, args.config, args.lang)


if __name__ == "__main__":
    sys.exit(main())
