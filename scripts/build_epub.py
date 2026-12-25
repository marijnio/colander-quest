#!/usr/bin/env python3
"""Compile story/graph.json + story/locales/<lang>.json into KOReader CYOA EPUBs."""

from __future__ import annotations

import argparse
import html
import io
import sys
from pathlib import Path
from typing import Any

from ebooklib import epub
from PIL import Image, ImageEnhance

# Ensure sibling imports work regardless of the caller's working directory.
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from story_loader import (  # noqa: E402
    get_paths,
    load_config,
    load_graph,
    load_locale,
    merge_story,
    resolve_cover_path,
    resolve_target_languages,
)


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


def format_with_bold_placeholder(template: str, placeholder: str, value: str) -> str:
    """Safely escape template text and substitute {placeholder} wrapped in <strong>."""
    token = f"{{{placeholder}}}"
    parts = template.split(token)
    strong_val = f"<strong>{html.escape(value)}</strong>"
    return strong_val.join(html.escape(part) for part in parts)


def render_xhtml_document(title: str, body_html: str, lang: str) -> bytes:
    """Wrap body HTML in a clean CREngine-safe XHTML document."""
    escaped_title = html.escape(title, quote=True)
    escaped_lang = html.escape(lang, quote=True)
    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" '
        '"http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{escaped_lang}">\n'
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


def render_title_page(story: dict[str, Any], config: dict[str, Any]) -> bytes:
    """Generate the localized typographic title page with Start Adventure CTA."""
    metadata = story["metadata"]
    ui = story["ui"]
    lang = story["language"]
    start_href = f'{html.escape(story["start_scene"], quote=True)}.xhtml'

    title = html.escape(metadata["title"])
    subtitle = html.escape(metadata["subtitle"])
    hero = html.escape(metadata["hero_name"])
    sidekick_display = html.escape(
        f"{metadata['sidekick_name']}, {metadata['sidekick_type']}"
    )
    version = str(story.get("version", "1.0.0"))
    kobo_model = str(config.get("kobo_model", "Kobo Clara HD"))
    edition_meta = html.escape(
        ui["edition_meta"].format(version=version, kobo_model=kobo_model)
    )
    start_badge = html.escape(story["badges"]["start_adventure"])

    body = f"""<div class="title-page">
  <p class="title-crest">{html.escape(ui["title_crest"])}</p>
  <h1 class="book-title">{title}</h1>
  <p class="book-subtitle">{subtitle}</p>
  <hr class="title-rule" />
  <p class="book-cast">{html.escape(ui["cast_prefix"])} <strong>{hero}</strong><br />{html.escape(ui["cast_conjunction"])} <strong>{sidekick_display}</strong></p>
  <div class="title-actions">
    <a class="choice-btn" href="{start_href}"><span class="gear-badge">[{start_badge}]</span> {html.escape(ui["start_cta"])}</a>
    <a class="secondary-link" href="grownups.xhtml">{html.escape(ui["grownups_link"])}</a>
  </div>
  <p class="book-meta">{edition_meta}</p>
</div>"""
    return render_xhtml_document(metadata["title"], body, lang)


def render_grownups_page(story: dict[str, Any]) -> bytes:
    """Generate a concise, localized 1-page Note for Grown-Ups with KOReader tips."""
    metadata = story["metadata"]
    gu = story["ui"]["grownups"]
    lang = story["language"]
    start_href = f'{html.escape(story["start_scene"], quote=True)}.xhtml'
    start_badge = html.escape(story["badges"]["start_adventure"])

    intro_html = format_with_bold_placeholder(gu["intro"], "title", metadata["title"])
    tips_html = "\n".join(
        f"    <li><strong>{html.escape(tip['lead'])}</strong> {html.escape(tip['body'])}</li>"
        for tip in gu["tips"]
    )
    how_to_read = html.escape(
        gu["how_to_read_body"].format(hero=metadata["hero_name"])
    )

    body = f"""<div class="grownups-note">
  <h1>{html.escape(gu["heading"])}</h1>
  <p>{intro_html}</p>
  <p><strong>{html.escape(gu["tips_heading"])}</strong></p>
  <ul>
{tips_html}
  </ul>
  <p><strong>{html.escape(gu["how_to_read_lead"])}</strong> {how_to_read}</p>
  <div class="choices">
    <a class="choice-btn" href="{start_href}"><span class="gear-badge">[{start_badge}]</span> {html.escape(gu["start_cta"])}</a>
    <a class="secondary-link" href="title.xhtml">{html.escape(gu["back_to_title"])}</a>
  </div>
</div>"""
    return render_xhtml_document(gu["heading"], body, lang)


def render_scene_page(
    scene: dict[str, Any],
    ui: dict[str, Any],
    lang: str,
    image_href: str | None,
) -> bytes:
    """Render a single localized CYOA scene as a self-contained XHTML page."""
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
            kicker = html.escape(ui["ending_kicker_incomplete"])
            parts.append(
                f'  <p class="ending-kicker ending-kicker-incomplete">{kicker}</p>'
            )
        else:
            kicker = html.escape(ui["ending_kicker_victory"])
            parts.append(f'  <p class="ending-kicker">{kicker}</p>')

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
            f'<span class="whisper-label">{html.escape(ui["whisper_label"])}</span> '
            f"{html.escape(whisper)}"
            f"</div>"
        )

    parts.append("</div>")
    return render_xhtml_document(scene["title"], "\n".join(parts), lang)


def build_epub_for_language(
    config: dict[str, Any],
    paths: dict[str, Path],
    graph: dict[str, Any],
    lang: str,
    output_override: str | None = None,
) -> Path:
    """Compile the EPUB archive for one language and return its output path."""
    locale = load_locale(paths["locales_dir"], lang)
    story = merge_story(graph, locale)
    metadata = story["metadata"]
    ui = story["ui"]
    scenes = story["scenes"]
    image_cfg = config.get("image_processing", {})
    css_path = paths["css_path"]
    images_dir = paths["images_dir"]

    if output_override:
        output_path = Path(output_override).resolve()
    else:
        template = config.get("output_filename_template", "{book_id}-{lang}.epub")
        filename = template.format(book_id=graph["book_id"], lang=lang)
        output_path = paths["output_dir"] / filename

    book = epub.EpubBook()
    book.set_identifier(f"{graph['book_id']}-{lang}-v{graph['version']}")
    book.set_title(metadata["title"])
    book.set_language(lang)
    book.add_author(metadata["author"])
    book.add_metadata("DC", "description", metadata["description"].format(**metadata))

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
        lang=lang,
    )
    title_item.set_content(render_title_page(story, config))
    title_item.add_item(css_item)
    book.add_item(title_item)

    grownups_item = epub.EpubHtml(
        uid="grownups",
        title=ui["grownups"]["heading"],
        file_name="grownups.xhtml",
        lang=lang,
    )
    grownups_item.set_content(render_grownups_page(story))
    grownups_item.add_item(css_item)
    book.add_item(grownups_item)

    # Cover image with per-locale override (cover_<lang>.png -> cover.png fallback)
    cover_source, cover_status = resolve_cover_path(images_dir, lang)
    if cover_source is not None:
        cover_cfg = {
            **image_cfg,
            "max_width": max(int(image_cfg.get("max_width", 700)), 900),
        }
        cover_bytes, _ = process_scene_image(cover_source, cover_cfg)
        book.set_cover("images/cover.png", cover_bytes, create_page=False)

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
            if img_source.is_file():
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
            lang=lang,
        )
        scene_item.set_content(render_scene_page(scene, ui, lang, image_href))
        scene_item.add_item(css_item)
        book.add_item(scene_item)
        scene_items.append(scene_item)

    # Minimal, spoiler-free Table of Contents
    start_href = f"{story['start_scene']}.xhtml"
    book.toc = (
        epub.Link("title.xhtml", ui["toc_title"], "toc_title"),
        epub.Link("grownups.xhtml", ui["toc_grownups"], "toc_grownups"),
        epub.Link(start_href, ui["toc_start"], "toc_start"),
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
        "text-only clean mode"
        if embedded_images == 0
        else "spot-vignette illustrated mode"
    )
    print(f"=== [{lang}] {metadata['title']} — EPUB Build Complete ===")
    print(f"Language         : {story['language_name']} ({lang})")
    print(f"Identifier       : {graph['book_id']}-{lang}-v{graph['version']}")
    print(f"Output EPUB      : {output_path} ({size_kb:.1f} KB)")
    print(f"Scenes compiled  : {len(scene_items)}")
    print(f"Cover image      : {cover_status}")
    print(
        f"Images           : {embedded_images} embedded, {pending_images} pending, "
        f"{text_only_scenes} text-only ({mode_label})"
    )
    print(
        f"Image profile    : {image_cfg.get('mode', 'monochrome')} "
        f"(max_width={image_cfg.get('max_width', 700)}px)"
    )
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build multi-language KOReader CYOA EPUBs from story/graph.json and story/locales/<lang>.json."
    )
    parser.add_argument(
        "--config",
        default="config.json",
        help="Path to config.json relative to repository root (default: config.json).",
    )
    parser.add_argument(
        "--lang",
        default="all",
        help="Language code to build (e.g. 'nl'), or 'all' (default: all).",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional override path for the output .epub file (requires a single --lang).",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    config = load_config(repo_root, args.config)
    paths = get_paths(repo_root, config)
    graph = load_graph(paths["graph_path"])

    try:
        target_langs = resolve_target_languages(paths["locales_dir"], args.lang)
    except (ValueError, FileNotFoundError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.output and len(target_langs) > 1:
        print(
            "ERROR: --output can only be used when building a single language "
            "(pass --lang <code>).",
            file=sys.stderr,
        )
        return 1

    for lang in target_langs:
        build_epub_for_language(
            config=config,
            paths=paths,
            graph=graph,
            lang=lang,
            output_override=args.output,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
