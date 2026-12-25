#!/usr/bin/env python3
"""Compile story/story_graph.json into a KOReader-optimized CYOA EPUB."""

from __future__ import annotations

import argparse
import html
import io
import json
import sys
from pathlib import Path
from typing import Any

from ebooklib import epub
from PIL import Image, ImageEnhance


def load_json(path: Path) -> Any:
    """Load and parse a UTF-8 JSON file."""
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def process_scene_image(
    image_path: Path, image_cfg: dict[str, Any]
) -> tuple[bytes, str]:
    """Resize and tune an optional v2 scene illustration for Kobo Clara E-Ink."""
    max_width = int(image_cfg.get("max_width", 1000))
    mode = str(image_cfg.get("mode", "monochrome")).lower()
    mono_contrast = float(image_cfg.get("monochrome_contrast", 1.15))
    colour_sat = float(image_cfg.get("colour_saturation", 1.15))
    output_format = str(image_cfg.get("output_format", "PNG")).upper()

    with Image.open(image_path) as img:
        img.load()

        # Resize proportionally if wider than max_width
        if img.width > max_width:
            ratio = max_width / float(img.width)
            new_height = max(1, int(round(img.height * ratio)))
            img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

        # Flatten alpha over pure white for clean E-Ink presentation
        if img.mode in ("RGBA", "LA") or (
            img.mode == "P" and "transparency" in img.info
        ):
            rgba = img.convert("RGBA")
            white_bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            img = Image.alpha_composite(white_bg, rgba).convert("RGB")
        elif img.mode not in ("RGB", "L"):
            img = img.convert("RGB")

        if mode == "monochrome":
            img = img.convert("L")
            if mono_contrast != 1.0:
                img = ImageEnhance.Contrast(img).enhance(mono_contrast)
        elif mode == "colour":
            img = img.convert("RGB")
            if colour_sat != 1.0:
                img = ImageEnhance.Color(img).enhance(colour_sat)

        buffer = io.BytesIO()
        save_kwargs: dict[str, Any] = {}
        if output_format == "PNG":
            save_kwargs["optimize"] = True
            media_type = "image/png"
        elif output_format in ("JPEG", "JPG"):
            output_format = "JPEG"
            save_kwargs["quality"] = 88
            media_type = "image/jpeg"
        else:
            output_format = "PNG"
            save_kwargs["optimize"] = True
            media_type = "image/png"

        img.save(buffer, format=output_format, **save_kwargs)
        return buffer.getvalue(), media_type


def render_xhtml_document(title: str, body_html: str) -> bytes:
    """Wrap body HTML in a clean CREngine-safe XHTML document."""
    escaped_title = html.escape(title, quote=True)
    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" '
        '"http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">\n'
        '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en">\n'
        "<head>\n"
        f"  <title>{escaped_title}</title>\n"
        '  <link rel="stylesheet" type="text/css" href="styles/koreader.css" />\n'
        "</head>\n"
        "<body>\n"
        f"{body_html}\n"
        "</body>\n"
        "</html>\n"
    )
    return doc.encode("utf-8")


def render_title_page(metadata: dict[str, Any], config: dict[str, Any]) -> bytes:
    """Generate the typographic title page with Start Adventure CTA."""
    title = html.escape(metadata["title"])
    subtitle = html.escape(metadata["subtitle"])
    hero = html.escape(metadata["hero_name"])
    sidekick = html.escape(
        config.get("sidekick_name_and_type", metadata["sidekick_name"])
    )
    version = html.escape(metadata.get("version", "1.0.0"))
    kobo_model = html.escape(config.get("kobo_model", "Kobo Clara"))

    body = f"""<div class="title-page">
  <p class="title-crest">Choose Your Own Backyard Adventure</p>
  <h1 class="book-title">{title}</h1>
  <p class="book-subtitle">{subtitle}</p>
  <hr class="title-rule" />
  <p class="book-cast">Starring <strong>{hero}</strong><br />and <strong>{sidekick}</strong></p>
  <div class="title-actions">
    <a class="choice-btn" href="scene_01.xhtml"><span class="gear-badge">[START ADVENTURE]</span> Cross into the Backyard Kingdom</a>
    <a class="secondary-link" href="grownups.xhtml">Note for Grown-Ups (KOReader Tips)</a>
  </div>
  <p class="book-meta">KOReader Edition v{version} &middot; Tuned for {kobo_model}</p>
</div>"""
    return render_xhtml_document(metadata["title"], body)


def render_grownups_page(metadata: dict[str, Any]) -> bytes:
    """Generate a concise 1-page Note for Grown-Ups with KOReader tips."""
    hero = html.escape(metadata["hero_name"])
    body = f"""<div class="grownups-note">
  <h1>Note for Grown-Ups</h1>
  <p>Welcome to <strong>{html.escape(metadata["title"])}</strong>! This interactive story is written for co-reading aloud with a six-year-old on a 6-inch Kobo Clara running KOReader.</p>
  <p><strong>Best KOReader Settings:</strong></p>
  <ul>
    <li><strong>Keep Embedded Styles ON:</strong> Leave publisher/embedded CSS enabled so choice buttons stay framed and easy for little fingers to tap.</li>
    <li><strong>Hide the Status Bar:</strong> Turning off the top and bottom status bars helps every scene, choice pair, and whisper fit cleanly on one screen.</li>
    <li><strong>Easy Back-Tracking:</strong> Want to test the other path? Use KOReader's link-history <em>Go Back</em> gesture to jump right back to the last choice.</li>
    <li><strong>No Spoilers:</strong> Each scene lives in its own file, and the Table of Contents lists only the start so curious taps never peek ahead.</li>
  </ul>
  <p><strong>How to Read Together:</strong> Let {hero} pick the gear for each challenge! A first slip leads to a funny reset and a second chance—while doubling down on impulses or rushing in panic can reach a gentle <em>Quest Incomplete</em> ending before sundown, with a button to reflect and try again. Four quiet <em>Co-Read Whispers</em> appear across the book as optional dinner-table or bedtime questions.</p>
  <div class="choices">
    <a class="choice-btn" href="scene_01.xhtml"><span class="gear-badge">[START ADVENTURE]</span> Begin the Quest</a>
    <a class="secondary-link" href="title.xhtml">Back to Title Page</a>
  </div>
</div>"""
    return render_xhtml_document("Note for Grown-Ups", body)


def render_scene_page(
    scene: dict[str, Any], image_href: str | None
) -> bytes:
    """Render a single CYOA scene as a self-contained XHTML page."""
    parts: list[str] = ['<div class="scene">']

    if image_href:
        alt_text = html.escape(scene["image"]["alt"], quote=True)
        parts.append(
            f'  <div class="scene-image-wrap">'
            f'<img class="scene-img" src="{html.escape(image_href, quote=True)}" alt="{alt_text}" />'
            f"</div>"
        )

    if scene.get("is_ending"):
        ending_type = scene.get("ending_type", "victory")
        if ending_type == "incomplete":
            parts.append(
                '  <p class="ending-kicker ending-kicker-incomplete">Quest Incomplete &mdash; Sundown Reached</p>'
            )
        else:
            parts.append('  <p class="ending-kicker">Adventure Complete</p>')

    parts.append(f'  <h1 class="scene-title">{html.escape(scene["title"])}</h1>')

    for paragraph in scene["paragraphs"]:
        parts.append(f'  <p class="scene-p">{html.escape(paragraph)}</p>')

    parts.append('  <div class="choices">')
    for choice in scene["choices"]:
        target_href = f'{html.escape(choice["target"], quote=True)}.xhtml'
        badge = html.escape(choice["badge"])
        label = html.escape(choice["label"])
        parts.append(
            f'    <a class="choice-btn" href="{target_href}">'
            f'<span class="gear-badge">[{badge}]</span> {label}'
            f"</a>"
        )
    parts.append("  </div>")

    whisper = scene.get("co_read_whisper")
    if whisper:
        parts.append(
            f'  <div class="co-read-whisper">'
            f'<span class="whisper-label">Co-Read Whisper:</span> '
            f"{html.escape(whisper)}"
            f"</div>"
        )

    parts.append("</div>")
    return render_xhtml_document(scene["title"], "\n".join(parts))


def build_epub(repo_root: Path, config_path: Path, output_override: str | None) -> Path:
    """Compile the EPUB archive and return its output path."""
    config = load_json(config_path)
    story_path = repo_root / config.get("story_file", "story/story_graph.json")
    css_path = repo_root / config.get("css_file", "styles/koreader.css")
    images_dir = repo_root / config.get("images_dir", "assets/images")
    output_path = (
        Path(output_override).resolve()
        if output_override
        else (repo_root / config.get("output_epub", "dist/the-backyard-citadel.epub"))
    )

    story = load_json(story_path)
    metadata = story["metadata"]
    scenes = story["scenes"]
    image_cfg = config.get("image_processing", {})

    book = epub.EpubBook()
    book.set_identifier(f"the-backyard-citadel-v{metadata.get('version', '1.0.0')}")
    book.set_title(metadata["title"])
    book.set_language(metadata.get("language", "en"))
    book.add_author(metadata.get("author", "The Backyard Citadel"))
    book.add_metadata(
        "DC",
        "description",
        f"{metadata['subtitle']} — A playable KOReader Choose Your Own Adventure starring {metadata['hero_name']} and {metadata['sidekick_name']}.",
    )

    # Embed CREngine-safe stylesheet
    css_bytes = css_path.read_bytes()
    css_item = epub.EpubItem(
        uid="koreader_css",
        file_name="styles/koreader.css",
        media_type="text/css",
        content=css_bytes,
    )
    book.add_item(css_item)

    # Front matter: Title Page & Note for Grown-Ups
    title_item = epub.EpubHtml(
        uid="title",
        title=metadata["title"],
        file_name="title.xhtml",
        lang=metadata.get("language", "en"),
    )
    title_item.set_content(render_title_page(metadata, config))
    title_item.add_item(css_item)
    book.add_item(title_item)

    grownups_item = epub.EpubHtml(
        uid="grownups",
        title="Note for Grown-Ups",
        file_name="grownups.xhtml",
        lang=metadata.get("language", "en"),
    )
    grownups_item.set_content(render_grownups_page(metadata))
    grownups_item.add_item(css_item)
    book.add_item(grownups_item)

    # Optional portrait cover image for KOReader's bookshelf/library browser
    cover_source = images_dir / "cover.png"
    cover_status = "none"
    if cover_source.exists():
        cover_cfg = {**image_cfg, "max_width": max(int(image_cfg.get("max_width", 700)), 900)}
        cover_bytes, _ = process_scene_image(cover_source, cover_cfg)
        book.set_cover("images/cover.png", cover_bytes, create_page=False)
        cover_status = "embedded (images/cover.png)"

    # One XHTML file per scene + conditional Pillow image pipeline
    scene_items: list[epub.EpubHtml] = []
    embedded_images = 0
    pending_images = 0
    text_only_scenes = 0

    for scene in scenes:
        sid = scene["id"]
        img_meta = scene.get("image")
        image_href: str | None = None

        if img_meta is None:
            text_only_scenes += 1
        else:
            img_filename = img_meta["filename"]
            img_source = images_dir / img_filename
            if img_source.exists():
                img_bytes, media_type = process_scene_image(img_source, image_cfg)
                image_href = f"images/{img_filename}"
                img_item = epub.EpubImage(
                    uid=f"img_{sid}",
                    file_name=image_href,
                    media_type=media_type,
                    content=img_bytes,
                )
                book.add_item(img_item)
                embedded_images += 1
            else:
                pending_images += 1

        scene_item = epub.EpubHtml(
            uid=sid,
            title=scene["title"],
            file_name=f"{sid}.xhtml",
            lang=metadata.get("language", "en"),
        )
        scene_item.set_content(render_scene_page(scene, image_href))
        scene_item.add_item(css_item)
        book.add_item(scene_item)
        scene_items.append(scene_item)

    # Minimal, spoiler-free Table of Contents
    book.toc = (
        epub.Link("title.xhtml", "Title Page", "toc_title"),
        epub.Link("grownups.xhtml", "Note for Grown-Ups", "toc_grownups"),
        epub.Link("scene_01.xhtml", "Start the Adventure", "toc_start"),
    )

    book.add_item(epub.EpubNcx())
    nav_item = epub.EpubNav()
    nav_item.add_item(css_item)
    book.add_item(nav_item)

    # Spine starts at Title Page -> Note for Grown-Ups -> Scenes (no nav page in linear reading flow)
    book.spine = [title_item, grownups_item, *scene_items]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    epub.write_epub(str(output_path), book, {})

    size_kb = output_path.stat().st_size / 1024.0
    mode_label = (
        "v1 text-only clean mode"
        if embedded_images == 0
        else "spot-vignette illustrated mode"
    )
    print("=== The Backyard Citadel — EPUB Build Complete ===")
    print(f"Output EPUB      : {output_path} ({size_kb:.1f} KB)")
    print(f"Scenes compiled  : {len(scene_items)}")
    print(f"Cover image      : {cover_status}")
    print(
        f"Images           : {embedded_images} embedded, {pending_images} pending, {text_only_scenes} text-only ({mode_label})"
    )
    print(f"Image profile    : {image_cfg.get('mode', 'monochrome')} (max_width={image_cfg.get('max_width', 700)}px)")
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build The Backyard Citadel KOReader CYOA EPUB."
    )
    parser.add_argument(
        "--config",
        default="config.json",
        help="Path to config.json relative to repository root (default: config.json).",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional override path for the output .epub file.",
    )
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parent.parent
    config_path = (repo_root / args.config).resolve()
    build_epub(repo_root, config_path, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
