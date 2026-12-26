#!/usr/bin/env python3
"""Compile story/graph.json + story/locales/<lang>.json into universal EPUB 3 CYOA ebooks."""

from __future__ import annotations

import argparse
import html
import io
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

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

OPF_NS = "http://www.idpf.org/2007/opf"
DC_NS = "http://purl.org/dc/elements/1.1/"
NCX_NS = "http://www.daisy.org/z3986/2005/ncx/"
XHTML_NS = "http://www.w3.org/1999/xhtml"
EPUB_NS = "http://www.idpf.org/2007/ops"
CONTAINER_NS = "urn:oasis:names:tc:opendocument:xmlns:container"

_XML_DECL_RE = re.compile(r"^\s*<\?xml[^?]*\?>\s*", re.IGNORECASE)
_DOCTYPE_RE = re.compile(r"^\s*<!DOCTYPE[^>]*>\s*", re.IGNORECASE)
_CSS_LINK_RE = re.compile(
    r'<link\b[^>]*\brel=["\']stylesheet["\'][^>]*?/?>\s*', re.IGNORECASE
)
_HEAD_CLOSE_RE = re.compile(r"</head>", re.IGNORECASE)


def process_scene_image(
    image_path: Path,
    image_cfg: dict[str, Any],
    max_width_override: int | None = None,
) -> tuple[bytes, str]:
    """Resize and tune a monochrome E-Ink illustration (8-bit grayscale PNG/JPEG)."""
    max_width = int(
        max_width_override
        if max_width_override is not None
        else image_cfg.get("max_width", 700)
    )
    contrast = float(
        image_cfg.get("contrast", image_cfg.get("monochrome_contrast", 1.15))
    )
    output_format = str(image_cfg.get("output_format", "PNG")).upper()

    with Image.open(image_path) as img:
        img.load()

        # Resize proportionally if wider than max_width
        if img.width > max_width:
            ratio = max_width / float(img.width)
            new_height = max(1, int(round(img.height * ratio)))
            img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

        # Flatten alpha over pure white so dark ink never disappears on Dark Mode themes
        if img.mode in ("RGBA", "LA") or (
            img.mode == "P" and "transparency" in img.info
        ):
            rgba = img.convert("RGBA")
            white_bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            img = Image.alpha_composite(white_bg, rgba).convert("RGB")
        elif img.mode not in ("RGB", "L"):
            img = img.convert("RGB")

        img = img.convert("L")
        if contrast != 1.0:
            img = ImageEnhance.Contrast(img).enhance(contrast)

        buffer = io.BytesIO()
        save_kwargs: dict[str, Any] = {}
        if output_format in ("JPEG", "JPG"):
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


def render_xhtml_document(
    title: str,
    body_html: str,
    lang: str,
    body_epub_type: str | None = None,
) -> bytes:
    """Wrap body HTML in a standards-compliant EPUB 3 XHTML5 document."""
    escaped_title = html.escape(title, quote=True)
    escaped_lang = html.escape(lang, quote=True)
    epub_type_attr = (
        f' epub:type="{html.escape(body_epub_type, quote=True)}"'
        if body_epub_type
        else ""
    )
    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<!DOCTYPE html>\n"
        '<html xmlns="http://www.w3.org/1999/xhtml" '
        'xmlns:epub="http://www.idpf.org/2007/ops" '
        f'xml:lang="{escaped_lang}" lang="{escaped_lang}">\n'
        "<head>\n"
        '  <meta charset="utf-8" />\n'
        f"  <title>{escaped_title}</title>\n"
        '  <link rel="stylesheet" type="text/css" href="styles/ereader.css" />\n'
        "</head>\n"
        f"<body{epub_type_attr}>\n"
        f"{body_html}\n"
        "</body>\n"
        "</html>\n"
    )
    return doc.encode("utf-8")


def render_title_page(story: dict[str, Any]) -> bytes:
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
    edition_meta = html.escape(ui["edition_meta"].format(version=version))
    start_badge = html.escape(story["badges"]["start_adventure"])

    body = f"""<div class="title-page">
  <p class="title-crest">{html.escape(ui["title_crest"])}</p>
  <h1 class="book-title">{title}</h1>
  <p class="book-subtitle">{subtitle}</p>
  <hr class="title-rule" />
  <p class="book-cast">{html.escape(ui["cast_prefix"])} <strong>{hero}</strong><br />{html.escape(ui["cast_conjunction"])} <strong>{sidekick_display}</strong></p>
  <div class="title-actions">
    <p class="choice-item"><a class="choice-btn" href="{start_href}"><span class="gear-badge">[{start_badge}]</span> {html.escape(ui["start_cta"])}</a></p>
    <p class="secondary-item"><a class="secondary-link" href="grownups.xhtml">{html.escape(ui["grownups_link"])}</a></p>
  </div>
  <p class="book-meta">{edition_meta}</p>
</div>"""
    return render_xhtml_document(
        metadata["title"], body, lang, body_epub_type="titlepage"
    )


def render_grownups_page(story: dict[str, Any]) -> bytes:
    """Generate a concise, localized 1-page Note for Grown-Ups with universal tips."""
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
  <div class="grownups-actions">
    <p class="choice-item"><a class="choice-btn" href="{start_href}"><span class="gear-badge">[{start_badge}]</span> {html.escape(gu["start_cta"])}</a></p>
    <p class="secondary-item"><a class="secondary-link" href="title.xhtml">{html.escape(gu["back_to_title"])}</a></p>
  </div>
</div>"""
    return render_xhtml_document(
        gu["heading"], body, lang, body_epub_type="foreword"
    )


def render_scene_story_page(
    scene: dict[str, Any],
    ui: dict[str, Any],
    lang: str,
    image_href: str | None,
    choices_href: str,
    is_start_scene: bool = False,
) -> bytes:
    """Render a scene's Story Page (illustration, title, prose, and turn-page cue)."""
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

    cue_text = ui["turn_page_ending"] if scene.get("is_ending") else ui["turn_page_choices"]
    parts.append(
        f'  <p class="turn-page-cue">'
        f'<a class="turn-page-link" href="{html.escape(choices_href, quote=True)}">'
        f"{html.escape(cue_text)}"
        f"</a>"
        f"</p>"
    )

    parts.append("</div>")
    return render_xhtml_document(
        scene["title"],
        "\n".join(parts),
        lang,
        body_epub_type="bodymatter" if is_start_scene else None,
    )


def render_scene_choices_page(
    scene: dict[str, Any],
    metadata: dict[str, Any],
    ui: dict[str, Any],
    lang: str,
) -> bytes:
    """Render a scene's dedicated Choices Page with all buttons and optional whisper."""
    if scene.get("is_ending"):
        if scene.get("ending_type") == "incomplete":
            heading = ui["choices_heading_incomplete"]
        else:
            heading = ui["choices_heading_victory"]
    else:
        heading = ui["choices_heading"].format(hero=metadata["hero_name"])

    parts: list[str] = [
        '<div class="choices-page">',
        f'  <p class="choices-scene-ref">{html.escape(scene["title"])}</p>',
        f'  <h1 class="choices-heading">{html.escape(heading)}</h1>',
        '  <div class="choices">',
    ]
    for choice in scene["choices"]:
        target_href = f'{html.escape(choice["target"], quote=True)}.xhtml'
        badge = html.escape(choice["badge"])
        label = html.escape(choice["label"])
        parts.append(
            f'    <p class="choice-item">'
            f'<a class="choice-btn" href="{target_href}">'
            f'<span class="gear-badge">[{badge}]</span> {label}'
            f"</a>"
            f"</p>"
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
    page_title = f'{scene["title"]} — {ui["choices_title_suffix"]}'
    return render_xhtml_document(
        page_title,
        "\n".join(parts),
        lang,
        body_epub_type=None,
    )


def render_nav_document(story: dict[str, Any]) -> bytes:
    """Generate a strict EPUB 3 nav.xhtml with spoiler-free TOC and landmarks."""
    lang = html.escape(story["language"], quote=True)
    ui = story["ui"]
    toc_heading = html.escape(ui["toc_heading"])
    toc_title = html.escape(ui["toc_title"])
    toc_grownups = html.escape(ui["toc_grownups"])
    toc_start = html.escape(ui["toc_start"])
    start_href = f'{html.escape(story["start_scene"], quote=True)}.xhtml'

    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<!DOCTYPE html>\n"
        '<html xmlns="http://www.w3.org/1999/xhtml" '
        'xmlns:epub="http://www.idpf.org/2007/ops" '
        f'xml:lang="{lang}" lang="{lang}">\n'
        "<head>\n"
        '  <meta charset="utf-8" />\n'
        f"  <title>{toc_heading}</title>\n"
        '  <link rel="stylesheet" type="text/css" href="styles/ereader.css" />\n'
        "</head>\n"
        "<body>\n"
        '  <nav epub:type="toc" id="toc">\n'
        f"    <h1>{toc_heading}</h1>\n"
        "    <ol>\n"
        f'      <li><a href="title.xhtml">{toc_title}</a></li>\n'
        f'      <li><a href="grownups.xhtml">{toc_grownups}</a></li>\n'
        f'      <li><a href="{start_href}">{toc_start}</a></li>\n'
        "    </ol>\n"
        "  </nav>\n"
        '  <nav epub:type="landmarks" id="landmarks" hidden="">\n'
        f"    <h2>{toc_heading}</h2>\n"
        "    <ol>\n"
        f'      <li><a epub:type="titlepage" href="title.xhtml">{toc_title}</a></li>\n'
        f'      <li><a epub:type="foreword" href="grownups.xhtml">{toc_grownups}</a></li>\n'
        f'      <li><a epub:type="bodymatter" href="{start_href}">{toc_start}</a></li>\n'
        "    </ol>\n"
        "  </nav>\n"
        "</body>\n"
        "</html>\n"
    )
    return doc.encode("utf-8")


def _normalize_content_xhtml(raw_bytes: bytes, lang: str, css_href: str) -> bytes:
    """Restore EPUB 3 XHTML5 declaration, namespaces, charset, and single stylesheet link."""
    text = raw_bytes.decode("utf-8")
    text = _XML_DECL_RE.sub("", text)
    text = _DOCTYPE_RE.sub("", text)
    # Remove any duplicate/injected stylesheet links so we emit exactly one.
    text = _CSS_LINK_RE.sub("", text)

    # Ensure <html> tag carries xmlns, xmlns:epub, xml:lang, and lang.
    def _fix_html_tag(match: re.Match[str]) -> str:
        attrs = match.group(1)
        escaped_lang = html.escape(lang, quote=True)
        if "xmlns=" not in attrs:
            attrs += ' xmlns="http://www.w3.org/1999/xhtml"'
        if "xmlns:epub=" not in attrs:
            attrs += ' xmlns:epub="http://www.idpf.org/2007/ops"'
        if "xml:lang=" not in attrs:
            attrs += f' xml:lang="{escaped_lang}"'
        if not re.search(r'(?<!xml:)lang=', attrs):
            attrs += f' lang="{escaped_lang}"'
        return f"<html{attrs}>"

    text = re.sub(r"<html([^>]*)>", _fix_html_tag, text, count=1, flags=re.IGNORECASE)

    # Ensure single stylesheet link (and charset meta) inside <head>.
    head_additions: list[str] = []
    if 'charset=' not in text.lower():
        head_additions.append('  <meta charset="utf-8" />')
    head_additions.append(
        f'  <link rel="stylesheet" type="text/css" href="{html.escape(css_href, quote=True)}" />'
    )
    injection = "\n".join(head_additions) + "\n</head>"
    text = _HEAD_CLOSE_RE.sub(injection, text, count=1)

    header = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n'
    return (header + text.lstrip()).encode("utf-8")


def _normalize_opf(opf_bytes: bytes, identifier: str) -> tuple[bytes, str]:
    """Ensure EPUB 3.0 metadata, dcterms:modified, and dual cover declarations."""
    ET.register_namespace("", OPF_NS)
    ET.register_namespace("dc", DC_NS)
    ET.register_namespace("dcterms", "http://purl.org/dc/terms/")
    root = ET.fromstring(opf_bytes)
    root.set("version", "3.0")

    metadata = root.find(f"{{{OPF_NS}}}metadata")
    manifest = root.find(f"{{{OPF_NS}}}manifest")

    # Ensure <meta property="dcterms:modified"> is present in UTC ISO-8601 format.
    if metadata is not None:
        has_modified = any(
            m.get("property") == "dcterms:modified"
            for m in metadata.findall(f"{{{OPF_NS}}}meta")
        )
        if not has_modified:
            mod_el = ET.SubElement(metadata, f"{{{OPF_NS}}}meta")
            mod_el.set("property", "dcterms:modified")
            mod_el.text = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # Keep cover id aligned if cover exists in manifest.
        cover_item_id: str | None = None
        if manifest is not None:
            for item in manifest.findall(f"{{{OPF_NS}}}item"):
                href = item.get("href", "")
                props = (item.get("properties") or "").split()
                if "cover-image" in props or href == "images/cover.png":
                    cover_item_id = item.get("id")
                    if "cover-image" not in props:
                        props.append("cover-image")
                        item.set("properties", " ".join(props))
                    break

        if cover_item_id is not None:
            cover_metas = [
                m
                for m in metadata.findall(f"{{{OPF_NS}}}meta")
                if m.get("name") == "cover"
            ]
            if cover_metas:
                cover_metas[0].set("content", cover_item_id)
                for extra in cover_metas[1:]:
                    metadata.remove(extra)
            else:
                cover_meta = ET.SubElement(metadata, f"{{{OPF_NS}}}meta")
                cover_meta.set("name", "cover")
                cover_meta.set("content", cover_item_id)

        # Ensure dc:identifier matches the expected identifier.
        id_el = metadata.find(f"{{{DC_NS}}}identifier")
        if id_el is not None:
            id_el.text = identifier

    # Ensure every spine item is linear="yes" (never linear="no").
    spine = root.find(f"{{{OPF_NS}}}spine")
    if spine is not None:
        for itemref in spine.findall(f"{{{OPF_NS}}}itemref"):
            if itemref.get("linear") == "no":
                itemref.set("linear", "yes")

    # Determine nav filename from manifest.
    nav_href = "nav.xhtml"
    if manifest is not None:
        for item in manifest.findall(f"{{{OPF_NS}}}item"):
            if "nav" in (item.get("properties") or "").split():
                nav_href = item.get("href", nav_href)
                break

    xml_out = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return xml_out + b"\n", nav_href


def _normalize_ncx(ncx_bytes: bytes, identifier: str) -> bytes:
    """Ensure toc.ncx dtb:uid matches OPF dc:identifier."""
    ET.register_namespace("", NCX_NS)
    root = ET.fromstring(ncx_bytes)
    head = root.find(f"{{{NCX_NS}}}head")
    if head is not None:
        found = False
        for meta in head.findall(f"{{{NCX_NS}}}meta"):
            if meta.get("name") == "dtb:uid":
                meta.set("content", identifier)
                found = True
                break
        if not found:
            meta = ET.SubElement(head, f"{{{NCX_NS}}}meta")
            meta.set("name", "dtb:uid")
            meta.set("content", identifier)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def normalize_epub_archive(
    epub_path: Path,
    story: dict[str, Any],
    identifier: str,
    original_xhtml: dict[str, bytes],
) -> None:
    """Normalize ebooklib output for strict EPUB 3 + EPUB 2 cross-device compatibility."""
    lang = story["language"]
    with zipfile.ZipFile(epub_path, "r") as zin:
        entries = {name: zin.read(name) for name in zin.namelist()}

    # Locate OPF path via META-INF/container.xml.
    container_root = ET.fromstring(entries["META-INF/container.xml"])
    rootfile = container_root.find(f".//{{{CONTAINER_NS}}}rootfile")
    if rootfile is None or "full-path" not in rootfile.attrib:
        raise RuntimeError("Invalid EPUB: missing rootfile in META-INF/container.xml")
    opf_path = rootfile.attrib["full-path"]
    opf_dir = str(Path(opf_path).parent)
    prefix = "" if opf_dir == "." else f"{opf_dir}/"

    # Normalize OPF metadata, cover tags, and spine linearity.
    entries[opf_path], nav_rel = _normalize_opf(entries[opf_path], identifier)
    nav_full = f"{prefix}{nav_rel}"

    # Write strict EPUB 3 nav.xhtml with non-empty localized title and landmarks.
    entries[nav_full] = render_nav_document(story)

    # Restore exact EPUB 3 XHTML5 content documents (ebooklib strips DOCTYPE/xml decl).
    for rel_name, doc_bytes in original_xhtml.items():
        full_name = f"{prefix}{rel_name}"
        if full_name in entries:
            entries[full_name] = _normalize_content_xhtml(
                doc_bytes, lang=lang, css_href="styles/ereader.css"
            )

    # Normalize any NCX file so dtb:uid matches OPF dc:identifier.
    for name in list(entries.keys()):
        if name.endswith(".ncx"):
            entries[name] = _normalize_ncx(entries[name], identifier)

    # Rewrite archive with mimetype first and uncompressed (ZIP_STORED).
    tmp_path = epub_path.with_suffix(".epub.tmp")
    with zipfile.ZipFile(tmp_path, "w") as zout:
        zout.writestr(
            zipfile.ZipInfo("mimetype"),
            b"application/epub+zip",
            compress_type=zipfile.ZIP_STORED,
        )
        for name in sorted(entries.keys()):
            if name == "mimetype":
                continue
            zout.writestr(name, entries[name], compress_type=zipfile.ZIP_DEFLATED)
    tmp_path.replace(epub_path)


def build_epub_for_language(
    config: dict[str, Any],
    paths: dict[str, Path],
    graph: dict[str, Any],
    lang: str,
    output_override: str | None = None,
) -> Path:
    """Compile the universal EPUB archive for one language and return its output path."""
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

    identifier = f"{graph['book_id']}-{lang}-v{graph['version']}"

    book = epub.EpubBook()
    book.set_identifier(identifier)
    book.set_title(metadata["title"])
    book.set_language(lang)
    book.add_author(metadata["author"])
    book.add_metadata("DC", "description", metadata["description"].format(**metadata))

    # Embed universal block/inline stylesheet
    css_bytes = css_path.read_bytes()
    css_item = epub.EpubItem(
        uid="ereader_css",
        file_name="styles/ereader.css",
        media_type="text/css",
        content=css_bytes,
    )
    book.add_item(css_item)

    original_xhtml: dict[str, bytes] = {}

    # Front matter: Title Page & Note for Grown-Ups
    title_bytes = render_title_page(story)
    original_xhtml["title.xhtml"] = title_bytes
    title_item = epub.EpubHtml(
        uid="title",
        title=metadata["title"],
        file_name="title.xhtml",
        lang=lang,
    )
    title_item.set_content(title_bytes)
    book.add_item(title_item)

    grownups_bytes = render_grownups_page(story)
    original_xhtml["grownups.xhtml"] = grownups_bytes
    grownups_item = epub.EpubHtml(
        uid="grownups",
        title=ui["grownups"]["heading"],
        file_name="grownups.xhtml",
        lang=lang,
    )
    grownups_item.set_content(grownups_bytes)
    book.add_item(grownups_item)

    # Cover image with per-locale override (cover_<lang>.png -> cover.png fallback)
    cover_source, cover_status = resolve_cover_path(images_dir, lang)
    cover_max_width = int(image_cfg.get("cover_max_width", 1000))
    if cover_source is not None:
        cover_bytes, _ = process_scene_image(
            cover_source, image_cfg, max_width_override=cover_max_width
        )
        book.set_cover("images/cover.png", cover_bytes, create_page=False)

    # One XHTML file per scene + conditional Pillow monochrome image pipeline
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

        scene_filename = f"{sid}.xhtml"
        choices_filename = f"{sid}_choices.xhtml"
        choices_page_title = f'{scene["title"]} — {ui["choices_title_suffix"]}'

        scene_bytes = render_scene_story_page(
            scene,
            ui,
            lang,
            image_href,
            choices_href=choices_filename,
            is_start_scene=(sid == story["start_scene"]),
        )
        original_xhtml[scene_filename] = scene_bytes

        scene_item = epub.EpubHtml(
            uid=sid,
            title=scene["title"],
            file_name=scene_filename,
            lang=lang,
        )
        scene_item.set_content(scene_bytes)
        book.add_item(scene_item)
        scene_items.append(scene_item)

        choices_bytes = render_scene_choices_page(
            scene,
            metadata,
            ui,
            lang,
        )
        original_xhtml[choices_filename] = choices_bytes

        choices_item = epub.EpubHtml(
            uid=f"{sid}_choices",
            title=choices_page_title,
            file_name=choices_filename,
            lang=lang,
        )
        choices_item.set_content(choices_bytes)
        book.add_item(choices_item)
        scene_items.append(choices_item)

    # Minimal, spoiler-free Table of Contents
    start_href = f"{story['start_scene']}.xhtml"
    book.toc = (
        epub.Link("title.xhtml", ui["toc_title"], "toc_title"),
        epub.Link("grownups.xhtml", ui["toc_grownups"], "toc_grownups"),
        epub.Link(start_href, ui["toc_start"], "toc_start"),
    )

    book.add_item(epub.EpubNcx())
    nav_item = epub.EpubNav(title=ui["toc_heading"])
    nav_item.lang = lang
    book.add_item(nav_item)

    # Spine starts at Title Page -> Note for Grown-Ups -> Scenes (all linear="yes")
    book.spine = [title_item, grownups_item, *scene_items]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    epub.write_epub(str(output_path), book, {})
    normalize_epub_archive(output_path, story, identifier, original_xhtml)

    size_kb = output_path.stat().st_size / 1024.0
    mode_label = (
        "text-only clean mode"
        if embedded_images == 0
        else "spot-vignette illustrated mode"
    )
    print(f"=== [{lang}] {metadata['title']} — EPUB Build Complete ===")
    print(f"Language         : {story['language_name']} ({lang})")
    print(f"Identifier       : {identifier}")
    print(f"Output EPUB      : {output_path} ({size_kb:.1f} KB)")
    print(f"Scenes compiled  : {len(scenes)} ({len(scene_items)} story+choices pages)")
    print(f"Cover image      : {cover_status}")
    print(
        f"Images           : {embedded_images} embedded, {pending_images} pending, "
        f"{text_only_scenes} text-only ({mode_label})"
    )
    print(
        f"Image profile    : monochrome grayscale "
        f"(max_width={image_cfg.get('max_width', 700)}px, "
        f"cover_max_width={cover_max_width}px)"
    )
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build universal multi-language CYOA EPUB 3 ebooks from story/graph.json and story/locales/<lang>.json."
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
