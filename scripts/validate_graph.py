#!/usr/bin/env python3
"""Validate story/story_graph.json for schema, reachability, Stoic integrity, and screen fit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, deque
from pathlib import Path
from typing import Any

REQUIRED_METADATA_KEYS = {
    "title",
    "subtitle",
    "author",
    "hero_name",
    "sidekick_name",
    "language",
    "version",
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
    "title",
    "act",
    "node_type",
    "stoic_pillar",
    "external_event",
    "paragraphs",
    "co_read_whisper",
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

CARDINAL_VIRTUE_BADGES = {
    "COLANDER HELM",
    "BINOCULARS",
    "TOWEL CAPE",
    "TURTLE SHELL",
}

IMPULSE_ACTION_BADGES = {
    "WOODEN SPOON",
    "KEEP SWATTING",
    "BIG SHOUT",
    "QUICK GRAB",
    "LOUD STOMP",
    "SPLASH THROUGH",
}

ALLOWED_BADGES = (
    CARDINAL_VIRTUE_BADGES
    | IMPULSE_ACTION_BADGES
    | {"IMPULSE", "RESET", "TRY AGAIN", "PLAY AGAIN"}
)

ALLOWED_ENDING_TYPES = {"victory", "incomplete"}

# Detect common Unicode emoji ranges so KOReader never displays empty glyph boxes.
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


def load_json(path: Path) -> Any:
    """Load and parse a UTF-8 JSON file."""
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def validate_graph(repo_root: Path, config_path: Path) -> int:
    """Run all validation checks and return an exit status (0 = pass, 1 = fail)."""
    errors: list[str] = []
    warnings: list[str] = []

    if not config_path.exists():
        print(f"ERROR: Config file not found: {config_path}", file=sys.stderr)
        return 1

    config = load_json(config_path)
    story_path = repo_root / config.get("story_file", "story/story_graph.json")
    images_dir = repo_root / config.get("images_dir", "assets/images")

    if not story_path.exists():
        print(f"ERROR: Story graph not found: {story_path}", file=sys.stderr)
        return 1

    try:
        data = load_json(story_path)
    except json.JSONDecodeError as exc:
        print(f"ERROR: Invalid JSON in {story_path}: {exc}", file=sys.stderr)
        return 1

    if not isinstance(data, dict):
        print("ERROR: Top-level story_graph.json must be a JSON object.", file=sys.stderr)
        return 1

    # 1. Validate top-level metadata and art_bible
    metadata = data.get("metadata")
    if not isinstance(metadata, dict):
        errors.append("Missing or invalid top-level 'metadata' object.")
    else:
        missing_meta = REQUIRED_METADATA_KEYS - set(metadata.keys())
        if missing_meta:
            errors.append(f"Missing metadata keys: {sorted(missing_meta)}")

    art_bible = data.get("art_bible")
    if not isinstance(art_bible, dict):
        errors.append("Missing or invalid top-level 'art_bible' object.")
    else:
        missing_art = REQUIRED_ART_BIBLE_KEYS - set(art_bible.keys())
        if missing_art:
            errors.append(f"Missing art_bible keys: {sorted(missing_art)}")

    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        errors.append("Top-level 'scenes' must be a non-empty array.")
        scenes = []

    # 2. Validate scene schema and collect IDs
    scene_by_id: dict[str, dict[str, Any]] = {}
    word_counts: dict[str, int] = {}
    badge_counts: Counter[str] = Counter()
    present_images: list[str] = []
    pending_images: list[str] = []
    text_only_scenes: list[str] = []
    whisper_scenes: list[str] = []

    for idx, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            errors.append(f"Scene at index {idx} is not an object.")
            continue

        missing_keys = REQUIRED_SCENE_KEYS - set(scene.keys())
        sid = scene.get("id", f"<index {idx}>")
        if missing_keys:
            errors.append(f"Scene '{sid}' missing required keys: {sorted(missing_keys)}")
            continue

        if not isinstance(sid, str) or not sid.strip():
            errors.append(f"Scene at index {idx} has an invalid 'id'.")
            continue

        if sid in scene_by_id:
            errors.append(f"Duplicate scene id: '{sid}'.")
            continue
        scene_by_id[sid] = scene

        if scene["act"] not in {1, 2, 3, 4}:
            errors.append(f"Scene '{sid}' has invalid act: {scene['act']!r} (expected 1-4).")

        if scene["node_type"] not in ALLOWED_NODE_TYPES:
            errors.append(
                f"Scene '{sid}' has invalid node_type: {scene['node_type']!r}."
            )

        if not isinstance(scene["is_ending"], bool):
            errors.append(f"Scene '{sid}' 'is_ending' must be a boolean.")

        if scene["is_ending"] and scene["node_type"] != "ending":
            errors.append(
                f"Scene '{sid}' has is_ending=true but node_type={scene['node_type']!r}."
            )
        if not scene["is_ending"] and scene["node_type"] == "ending":
            errors.append(f"Scene '{sid}' has node_type='ending' but is_ending=false.")

        if scene["is_ending"]:
            ending_type = scene.get("ending_type")
            if ending_type not in ALLOWED_ENDING_TYPES:
                errors.append(
                    f"Ending scene '{sid}' must define 'ending_type' in {sorted(ALLOWED_ENDING_TYPES)}, got {ending_type!r}."
                )
        elif "ending_type" in scene and scene.get("ending_type") is not None:
            errors.append(
                f"Non-ending scene '{sid}' should not define 'ending_type'."
            )

        paragraphs = scene["paragraphs"]
        if not isinstance(paragraphs, list) or not paragraphs or not all(
            isinstance(p, str) and p.strip() for p in paragraphs
        ):
            errors.append(f"Scene '{sid}' must have a non-empty list of paragraph strings.")
        else:
            wc = count_words(paragraphs)
            word_counts[sid] = wc
            if wc > 110:
                warnings.append(
                    f"Scene '{sid}' ({scene['title']}) has {wc} words (exceeds 110-word single-screen limit)."
                )
            elif wc < 65:
                warnings.append(
                    f"Scene '{sid}' ({scene['title']}) has {wc} words (below 65-word target range)."
                )

        # Check co_read_whisper
        whisper = scene["co_read_whisper"]
        if whisper is not None:
            if not isinstance(whisper, str) or not whisper.strip():
                errors.append(f"Scene '{sid}' has invalid non-null co_read_whisper.")
            else:
                whisper_scenes.append(sid)

        # Check image schema and presence (null = intentionally text-only scene)
        img = scene["image"]
        if img is None:
            text_only_scenes.append(sid)
        elif not isinstance(img, dict) or not all(
            isinstance(img.get(k), str) and img.get(k, "").strip()
            for k in ("filename", "alt", "prompt")
        ):
            errors.append(
                f"Scene '{sid}' image must be null or an object with non-empty 'filename', 'alt', and 'prompt'."
            )
        else:
            img_file = images_dir / img["filename"]
            if img_file.exists():
                present_images.append(img["filename"])
            else:
                pending_images.append(img["filename"])

        # Check reader-visible strings for emojis or leaked scene IDs
        reader_texts = [str(scene["title"])]
        if isinstance(paragraphs, list):
            reader_texts.extend(str(p) for p in paragraphs)
        if isinstance(whisper, str):
            reader_texts.append(whisper)

        choices = scene["choices"]
        if not isinstance(choices, list):
            errors.append(f"Scene '{sid}' 'choices' must be an array.")
            choices = []

        if not scene["is_ending"] and len(choices) < 1:
            errors.append(f"Non-ending scene '{sid}' must have at least 1 choice.")

        for c_idx, choice in enumerate(choices):
            if not isinstance(choice, dict):
                errors.append(f"Scene '{sid}' choice #{c_idx} is not an object.")
                continue
            for key in ("badge", "label", "target", "stoic_tag"):
                if not isinstance(choice.get(key), str) or not choice[key].strip():
                    errors.append(
                        f"Scene '{sid}' choice #{c_idx} missing or invalid '{key}'."
                    )
            badge = choice.get("badge", "")
            if badge and badge not in ALLOWED_BADGES:
                errors.append(
                    f"Scene '{sid}' choice #{c_idx} has disallowed badge {badge!r}."
                )
            elif badge:
                badge_counts[badge] += 1

            label = choice.get("label", "")
            if isinstance(label, str):
                reader_texts.append(label)

        for text in reader_texts:
            if EMOJI_RE.search(text):
                errors.append(
                    f"Scene '{sid}' contains a color emoji in reader-visible text (unsupported on KOReader)."
                )
            if SCENE_ID_LEAK_RE.search(text):
                errors.append(
                    f"Scene '{sid}' leaks an internal scene ID in reader-visible text: {text!r}"
                )

    # 3. Validate targets and endings
    if "scene_01" not in scene_by_id:
        errors.append("Root scene 'scene_01' is missing.")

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
                    f"Scene '{sid}' has broken target link: '{target}'."
                )
            else:
                reverse_adj[target].add(sid)
                if target in seen_targets:
                    warnings.append(
                        f"Scene '{sid}' has multiple choices pointing to the same target '{target}'."
                    )
                seen_targets.add(target)

        if scene.get("is_ending"):
            links_to_start = any(c.get("target") == "scene_01" for c in choices)
            if not links_to_start:
                errors.append(
                    f"Ending scene '{sid}' must include a choice linking back to 'scene_01'."
                )

    # 4. Reachability via BFS from scene_01
    reachable: set[str] = set()
    if "scene_01" in scene_by_id:
        queue: deque[str] = deque(["scene_01"])
        reachable.add("scene_01")
        while queue:
            curr = queue.popleft()
            for choice in scene_by_id[curr].get("choices", []):
                nxt = choice.get("target")
                if nxt in scene_by_id and nxt not in reachable:
                    reachable.add(nxt)
                    queue.append(nxt)

    orphaned = sorted(set(scene_by_id.keys()) - reachable)
    if orphaned:
        errors.append(f"Unreachable/orphaned scenes from 'scene_01': {orphaned}")

    # Reverse reachability from endings (verify no trap loops / dead-ends)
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

    # 5. Stoic design integrity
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

    # Reverse reachability specifically from victory endings (verify reset nodes recover)
    can_reach_victory: set[str] = set(victory_endings)
    vic_queue: deque[str] = deque(victory_endings)
    while vic_queue:
        curr = vic_queue.popleft()
        for parent in reverse_adj.get(curr, set()):
            if parent not in can_reach_victory:
                can_reach_victory.add(parent)
                vic_queue.append(parent)

    missing_virtues = sorted(CARDINAL_VIRTUE_BADGES - set(badge_counts.keys()))
    if missing_virtues:
        errors.append(
            f"Missing Cardinal Virtue gear badges in graph: {missing_virtues}"
        )

    def is_impulse_choice(choice: dict[str, Any]) -> bool:
        return str(choice.get("stoic_tag", "")).startswith("impulse_")

    impulse_pause_nodes = [
        sid for sid, sc in scene_by_id.items() if sc.get("node_type") == "impulse_vs_pause"
    ]
    if not impulse_pause_nodes:
        errors.append("Story graph must include at least one 'impulse_vs_pause' node.")

    for sid in impulse_pause_nodes:
        choices = scene_by_id[sid].get("choices", [])
        impulse_choices = [c for c in choices if is_impulse_choice(c)]
        calm_choices = [c for c in choices if not is_impulse_choice(c)]
        if not impulse_choices:
            errors.append(
                f"Scene '{sid}' is marked 'impulse_vs_pause' but has no 'impulse_*' choice."
            )
        if not calm_choices:
            errors.append(
                f"Scene '{sid}' is marked 'impulse_vs_pause' but has no pause/virtue choice."
            )
        for ic in impulse_choices:
            target = ic.get("target")
            target_scene = scene_by_id.get(target)
            if target_scene and target_scene.get("node_type") != "reset":
                errors.append(
                    f"First-time impulse choice in '{sid}' should route to a 'reset' node, got '{target}' ({target_scene.get('node_type')!r})."
                )

    reset_node_ids = [
        sid for sid, sc in scene_by_id.items() if sc.get("node_type") == "reset"
    ]
    for sid in reset_node_ids:
        choices = scene_by_id[sid].get("choices", [])
        has_victory_recovery = any(
            c.get("badge") == "RESET" and c.get("target") in can_reach_victory
            for c in choices
        )
        if not has_victory_recovery:
            errors.append(
                f"Reset node '{sid}' must include a 'RESET' choice that can reach a victory ending."
            )

    # Check EVERY impulse_* choice across the whole graph
    for sid, scene in scene_by_id.items():
        for choice in scene.get("choices", []):
            if is_impulse_choice(choice):
                target = choice.get("target")
                target_scene = scene_by_id.get(target)
                if not target_scene:
                    continue
                if target_scene.get("is_ending") and target_scene.get("ending_type") == "victory":
                    errors.append(
                        f"Impulse choice in '{sid}' routes to victory ending '{target}' (should never reward impulse with victory)."
                    )
                if target not in can_reach_ending:
                    errors.append(
                        f"Impulse choice in '{sid}' targets '{target}', which cannot reach any ending."
                    )

    if len(whisper_scenes) != 4:
        warnings.append(
            f"Expected exactly 4 co_read_whisper prompts; found {len(whisper_scenes)} ({whisper_scenes})."
        )

    # 6. Print stats summary
    total_nodes = len(scene_by_id)
    reset_nodes = len(reset_node_ids)
    avg_words = (sum(word_counts.values()) / len(word_counts)) if word_counts else 0.0
    min_wc = min(word_counts.items(), key=lambda x: x[1]) if word_counts else ("-", 0)
    max_wc = max(word_counts.items(), key=lambda x: x[1]) if word_counts else ("-", 0)

    print("=== The Backyard Citadel — Graph Validation Summary ===")
    print(f"Story file       : {story_path}")
    print(f"Total scenes     : {total_nodes} (reachable: {len(reachable)}/{total_nodes})")
    print(f"Victory endings  : {len(victory_endings)}")
    print(f"Incomplete ends  : {len(incomplete_endings)}")
    print(f"Reset nodes      : {reset_nodes}")
    print(f"Co-Read Whispers : {len(whisper_scenes)} ({', '.join(whisper_scenes)})")
    print(
        f"Word count/scene : avg {avg_words:.1f} | min {min_wc[1]} ({min_wc[0]}) | max {max_wc[1]} ({max_wc[0]})"
    )
    print(
        "Virtue badges    : "
        + ", ".join(f"{b}={badge_counts[b]}" for b in sorted(CARDINAL_VIRTUE_BADGES))
    )
    print(
        f"Scene images     : {len(present_images)} present, {len(pending_images)} pending ({len(text_only_scenes)} intentional text-only)"
    )

    if warnings:
        print("\nWarnings:")
        for w in warnings:
            print(f"  [WARN] {w}")

    if errors:
        print("\nErrors:", file=sys.stderr)
        for e in errors:
            print(f"  [FAIL] {e}", file=sys.stderr)
        return 1

    print("\nValidation PASSED with 0 errors.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate The Backyard Citadel CYOA story graph."
    )
    parser.add_argument(
        "--config",
        default="config.json",
        help="Path to config.json relative to repository root (default: config.json).",
    )
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parent.parent
    config_path = (repo_root / args.config).resolve()
    return validate_graph(repo_root, config_path)


if __name__ == "__main__":
    sys.exit(main())
