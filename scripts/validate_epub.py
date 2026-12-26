#!/usr/bin/env python3
"""Validate compiled EPUB archives for universal touchscreen e-reader compatibility."""

from __future__ import annotations

import argparse
import io
import posixpath
import re
import sys
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from PIL import Image

# Ensure sibling imports work regardless of the caller's working directory.
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from story_loader import (  # noqa: E402
    get_paths,
    load_config,
    load_graph,
    resolve_target_languages,
)

CONTAINER_NS = "urn:oasis:names:tc:opendocument:xmlns:container"
OPF_NS = "http://www.idpf.org/2007/opf"
DC_NS = "http://purl.org/dc/elements/1.1/"
NCX_NS = "http://www.daisy.org/z3986/2005/ncx/"
XHTML_NS = "http://www.w3.org/1999/xhtml"
EPUB_NS = "http://www.idpf.org/2007/ops"

EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F1E6-\U0001F1FF"
    "]",
    flags=re.UNICODE,
)

CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
BODY_RULE_RE = re.compile(r"(?:^|[}\s])body\s*\{([^}]*)\}", re.IGNORECASE)
HARDCODED_BLACK_RE = re.compile(
    r"(?:#000(?:000)?\b|rgb\s*\(\s*0\s*,\s*0\s*,\s*0\s*\))", re.IGNORECASE
)
FORBIDDEN_LAYOUT_RE = re.compile(
    r"(?:display\s*:\s*(?:inline-)?(?:flex|grid)\b|position\s*:\s*(?:fixed|absolute)\b)",
    re.IGNORECASE,
)


def _strip_fragment(href: str) -> str:
    return href.split("#", 1)[0]


def validate_css_content(css_text: str, errors: list[str]) -> None:
    """Ensure stylesheet stays block/inline, Dark-Mode safe, and user-font friendly."""
    stripped = CSS_COMMENT_RE.sub("", css_text)

    if FORBIDDEN_LAYOUT_RE.search(stripped):
        errors.append(
            "CSS uses forbidden layout properties (flex/grid/fixed/absolute positioning)."
        )

    black_match = HARDCODED_BLACK_RE.search(stripped)
    if black_match:
        errors.append(
            f"CSS contains hardcoded black color {black_match.group(0)!r} "
            "(omit border color to preserve Dark/Night Mode compatibility)."
        )

    for body_match in BODY_RULE_RE.finditer(stripped):
        body_block = body_match.group(1)
        if re.search(r"\bfont-family\s*:", body_block, re.IGNORECASE):
            errors.append(
                "CSS sets 'font-family' on body (overrides reader font settings such as OpenDyslexic)."
            )
        if re.search(r"\bline-height\s*:", body_block, re.IGNORECASE):
            errors.append(
                "CSS sets 'line-height' on body (overrides reader line-spacing sliders)."
            )


def validate_epub_file(
    epub_path: Path,
    image_cfg: dict[str, Any],
    expected_start_scene: str | None = None,
) -> list[str]:
    """Run structural, EPUB 3/2, Send-to-Kindle, CSS, and grayscale image checks on an EPUB."""
    errors: list[str] = []

    if not epub_path.is_file():
        return [f"EPUB file not found: {epub_path}"]

    try:
        zf = zipfile.ZipFile(epub_path, "r")
    except zipfile.BadZipFile as exc:
        return [f"Invalid ZIP/EPUB archive: {exc}"]

    with zf:
        infos = zf.infolist()
        names = [info.filename for info in infos]
        name_set = set(names)

        # 1. Archive structure & mimetype rules
        if not infos or infos[0].filename != "mimetype":
            errors.append("First ZIP entry must be 'mimetype'.")
        else:
            if infos[0].compress_type != zipfile.ZIP_STORED:
                errors.append("'mimetype' must be stored uncompressed (ZIP_STORED).")
            mime_bytes = zf.read("mimetype")
            if mime_bytes != b"application/epub+zip":
                errors.append(
                    f"'mimetype' content must be b'application/epub+zip', got {mime_bytes!r}."
                )

        if "META-INF/container.xml" not in name_set:
            errors.append("Missing 'META-INF/container.xml'.")
            return errors

        container_root = ET.fromstring(zf.read("META-INF/container.xml"))
        rootfile = container_root.find(f".//{{{CONTAINER_NS}}}rootfile")
        if rootfile is None or not rootfile.get("full-path"):
            errors.append("META-INF/container.xml missing <rootfile full-path=...>.")
            return errors

        opf_path = rootfile.get("full-path", "")
        if opf_path not in name_set:
            errors.append(f"OPF file referenced in container.xml not found: {opf_path}")
            return errors

        opf_dir = posixpath.dirname(opf_path)

        def resolve_opf_rel(href: str) -> str:
            joined = posixpath.join(opf_dir, href) if opf_dir else href
            return posixpath.normpath(joined)

        # 2. OPF metadata, manifest, cover, and spine
        opf_root = ET.fromstring(zf.read(opf_path))
        if opf_root.get("version") != "3.0":
            errors.append(
                f"OPF version must be '3.0', got {opf_root.get('version')!r}."
            )

        metadata = opf_root.find(f"{{{OPF_NS}}}metadata")
        manifest = opf_root.find(f"{{{OPF_NS}}}manifest")
        spine = opf_root.find(f"{{{OPF_NS}}}spine")

        if metadata is None or manifest is None or spine is None:
            errors.append("OPF missing required <metadata>, <manifest>, or <spine>.")
            return errors

        dc_id_el = metadata.find(f"{{{DC_NS}}}identifier")
        dc_title_el = metadata.find(f"{{{DC_NS}}}title")
        dc_lang_el = metadata.find(f"{{{DC_NS}}}language")

        dc_id = (dc_id_el.text or "").strip() if dc_id_el is not None else ""
        dc_title = (dc_title_el.text or "").strip() if dc_title_el is not None else ""
        dc_lang = (dc_lang_el.text or "").strip() if dc_lang_el is not None else ""

        if not dc_id:
            errors.append("OPF missing non-empty <dc:identifier>.")
        if not dc_title:
            errors.append("OPF missing non-empty <dc:title>.")
        if not dc_lang:
            errors.append("OPF missing non-empty <dc:language>.")

        has_modified = any(
            m.get("property") == "dcterms:modified" and (m.text or "").strip()
            for m in metadata.findall(f"{{{OPF_NS}}}meta")
        )
        if not has_modified:
            errors.append("OPF missing <meta property='dcterms:modified'>.")

        manifest_items: dict[str, ET.Element] = {}
        cover_item_id: str | None = None
        nav_item: ET.Element | None = None
        ncx_item: ET.Element | None = None
        css_item: ET.Element | None = None

        for item in manifest.findall(f"{{{OPF_NS}}}item"):
            iid = item.get("id", "")
            href = item.get("href", "")
            mtype = item.get("media-type", "")
            props = (item.get("properties") or "").split()
            manifest_items[iid] = item

            if "cover-image" in props:
                cover_item_id = iid
            if "nav" in props:
                nav_item = item
            if mtype == "application/x-dtbncx+xml":
                ncx_item = item
            if href == "styles/ereader.css" and mtype == "text/css":
                css_item = item

            full_href = resolve_opf_rel(href)
            if full_href not in name_set:
                errors.append(f"Manifest item '{iid}' points to missing file: {full_href}")

        if cover_item_id is None:
            errors.append("OPF manifest missing item with properties='cover-image'.")
        else:
            meta_covers = [
                m.get("content", "")
                for m in metadata.findall(f"{{{OPF_NS}}}meta")
                if m.get("name") == "cover"
            ]
            if cover_item_id not in meta_covers:
                errors.append(
                    f"OPF metadata missing legacy <meta name='cover' content='{cover_item_id}'/>."
                )

        if nav_item is None:
            errors.append("OPF manifest missing EPUB 3 navigation document (properties='nav').")
        if ncx_item is None:
            errors.append("OPF manifest missing EPUB 2 NCX fallback (toc.ncx).")
        if css_item is None:
            errors.append("OPF manifest missing stylesheet 'styles/ereader.css'.")

        spine_paths: set[str] = set()
        spine_list: list[str] = []
        for itemref in spine.findall(f"{{{OPF_NS}}}itemref"):
            idref = itemref.get("idref", "")
            if itemref.get("linear") == "no":
                errors.append(f"Spine itemref '{idref}' must not use linear='no'.")
            if idref not in manifest_items:
                errors.append(f"Spine references unknown manifest id '{idref}'.")
            else:
                resolved = resolve_opf_rel(manifest_items[idref].get("href", ""))
                spine_paths.add(resolved)
                spine_list.append(resolved)

        # 2b. Paired two-page scene spine order audit
        for idx, sp_path in enumerate(spine_list):
            base = posixpath.basename(sp_path)
            if not (base.startswith("scene_") and base.endswith(".xhtml")):
                continue
            if base.endswith("_choices.xhtml"):
                expected_prev = base[: -len("_choices.xhtml")] + ".xhtml"
                prev_base = posixpath.basename(spine_list[idx - 1]) if idx > 0 else None
                if prev_base != expected_prev:
                    errors.append(
                        f"Choices page '{sp_path}' must immediately follow '{expected_prev}' in the spine "
                        f"(preceded by {prev_base!r})."
                    )
            else:
                expected_next = base[: -len(".xhtml")] + "_choices.xhtml"
                next_base = (
                    posixpath.basename(spine_list[idx + 1])
                    if idx + 1 < len(spine_list)
                    else None
                )
                if next_base != expected_next:
                    errors.append(
                        f"Story page '{sp_path}' must be immediately followed by '{expected_next}' in the spine "
                        f"(followed by {next_base!r})."
                    )

        # 3. Spoiler-free TOC (nav.xhtml & toc.ncx)
        expected_toc = {"title.xhtml", "grownups.xhtml"}
        if expected_start_scene:
            expected_toc.add(f"{expected_start_scene}.xhtml")

        if nav_item is not None:
            nav_full = resolve_opf_rel(nav_item.get("href", ""))
            if nav_full in name_set:
                nav_bytes = zf.read(nav_full)
                nav_text = nav_bytes.decode("utf-8")
                if not nav_text.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>'):
                    errors.append(f"{nav_full} must start with UTF-8 XML declaration and XHTML5 <!DOCTYPE html>.")
                nav_root = ET.fromstring(nav_bytes)
                title_el = nav_root.find(f".//{{{XHTML_NS}}}title")
                if title_el is None or not (title_el.text or "").strip():
                    errors.append(f"{nav_full} must have a non-empty <title>.")
                toc_nav = None
                for nav_el in nav_root.findall(f".//{{{XHTML_NS}}}nav"):
                    if nav_el.get(f"{{{EPUB_NS}}}type") == "toc":
                        toc_nav = nav_el
                        break
                if toc_nav is None:
                    errors.append(f"{nav_full} missing <nav epub:type='toc'>.")
                else:
                    toc_hrefs = [
                        _strip_fragment(a.get("href", ""))
                        for a in toc_nav.findall(f".//{{{XHTML_NS}}}a")
                    ]
                    if len(toc_hrefs) != 3:
                        errors.append(
                            f"{nav_full} TOC must have exactly 3 spoiler-free entries, got {len(toc_hrefs)} ({toc_hrefs})."
                        )
                    elif expected_start_scene and set(toc_hrefs) != expected_toc:
                        errors.append(
                            f"{nav_full} TOC entries {toc_hrefs} do not match expected {sorted(expected_toc)}."
                        )

        if ncx_item is not None:
            ncx_full = resolve_opf_rel(ncx_item.get("href", ""))
            if ncx_full in name_set:
                ncx_root = ET.fromstring(zf.read(ncx_full))
                dtb_uid = ""
                for meta in ncx_root.findall(f".//{{{NCX_NS}}}meta"):
                    if meta.get("name") == "dtb:uid":
                        dtb_uid = (meta.get("content") or "").strip()
                        break
                if dtb_uid != dc_id:
                    errors.append(
                        f"{ncx_full} dtb:uid ({dtb_uid!r}) does not match OPF dc:identifier ({dc_id!r})."
                    )
                ncx_srcs = [
                    _strip_fragment(c.get("src", ""))
                    for c in ncx_root.findall(f".//{{{NCX_NS}}}content")
                ]
                if len(ncx_srcs) != 3:
                    errors.append(
                        f"{ncx_full} must have exactly 3 spoiler-free navPoints, got {len(ncx_srcs)} ({ncx_srcs})."
                    )
                elif expected_start_scene and set(ncx_srcs) != expected_toc:
                    errors.append(
                        f"{ncx_full} navPoint sources {ncx_srcs} do not match expected {sorted(expected_toc)}."
                    )

        # 4. XHTML hygiene & internal link checks
        for iid, item in manifest_items.items():
            if item.get("media-type") != "application/xhtml+xml":
                continue
            full_path = resolve_opf_rel(item.get("href", ""))
            if full_path not in name_set:
                continue
            raw_bytes = zf.read(full_path)
            raw_text = raw_bytes.decode("utf-8")

            if not raw_text.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>'):
                errors.append(
                    f"{full_path} must start with UTF-8 XML declaration and XHTML5 <!DOCTYPE html>."
                )
            if 'charset="utf-8"' not in raw_text.lower() and "charset='utf-8'" not in raw_text.lower():
                errors.append(f"{full_path} missing <meta charset='utf-8' />.")
            if re.search(r"\btabindex\s*=", raw_text, re.IGNORECASE):
                errors.append(f"{full_path} contains forbidden 'tabindex' attribute (breaks Kindle KFX).")
            if EMOJI_RE.search(raw_text):
                errors.append(f"{full_path} contains a color emoji character.")

            doc_root = ET.fromstring(raw_bytes)
            xml_lang = doc_root.get("{http://www.w3.org/XML/1998/namespace}lang", "")
            if dc_lang and xml_lang != dc_lang:
                errors.append(
                    f"{full_path} xml:lang ({xml_lang!r}) does not match OPF dc:language ({dc_lang!r})."
                )

            links = [
                el
                for el in doc_root.findall(f".//{{{XHTML_NS}}}link")
                if (el.get("rel") or "").lower() == "stylesheet"
            ]
            if len(links) != 1 or links[0].get("href") != "styles/ereader.css":
                errors.append(
                    f"{full_path} must contain exactly 1 stylesheet link to 'styles/ereader.css', "
                    f"found {[l.get('href') for l in links]}."
                )

            doc_dir = posixpath.dirname(full_path)
            a_hrefs: list[str] = []
            for a_el in doc_root.findall(f".//{{{XHTML_NS}}}a"):
                href = a_el.get("href", "")
                if not href or href.startswith(("http://", "https://", "mailto:")):
                    continue
                a_hrefs.append(href)
                target_rel = _strip_fragment(href)
                if not target_rel:
                    continue
                target_full = posixpath.normpath(
                    posixpath.join(doc_dir, target_rel) if doc_dir else target_rel
                )
                if target_full not in spine_paths:
                    errors.append(
                        f"{full_path} has link '{href}' -> '{target_full}' which is not in the spine."
                    )

            doc_base = posixpath.basename(full_path)
            if doc_base.startswith("scene_") and doc_base.endswith(".xhtml"):
                choice_items = [
                    el
                    for el in doc_root.findall(f".//{{{XHTML_NS}}}p")
                    if "choice-item" in (el.get("class") or "").split()
                ]
                if doc_base.endswith("_choices.xhtml"):
                    if not choice_items:
                        errors.append(
                            f"{full_path} must contain at least one <p class='choice-item'>."
                        )
                    has_choices_heading = any(
                        "choices-heading" in (el.get("class") or "").split()
                        for el in doc_root.findall(f".//{{{XHTML_NS}}}h1")
                    )
                    if not has_choices_heading:
                        errors.append(
                            f"{full_path} must contain an <h1 class='choices-heading'>."
                        )
                else:
                    if choice_items:
                        errors.append(
                            f"{full_path} (story page) must not contain <p class='choice-item'> buttons."
                        )
                    expected_choices_href = doc_base[: -len(".xhtml")] + "_choices.xhtml"
                    if not any(_strip_fragment(h) == expected_choices_href for h in a_hrefs):
                        errors.append(
                            f"{full_path} (story page) must contain a link to '{expected_choices_href}'."
                        )

        # 5. CSS rules
        if css_item is not None:
            css_full = resolve_opf_rel(css_item.get("href", ""))
            if css_full in name_set:
                validate_css_content(zf.read(css_full).decode("utf-8"), errors)

        # 6. Embedded monochrome image checks
        max_scene_w = int(image_cfg.get("max_width", 700))
        max_cover_w = int(image_cfg.get("cover_max_width", 1000))
        cover_full = (
            resolve_opf_rel(manifest_items[cover_item_id].get("href", ""))
            if cover_item_id and cover_item_id in manifest_items
            else None
        )

        for iid, item in manifest_items.items():
            mtype = item.get("media-type", "")
            if not mtype.startswith("image/"):
                continue
            full_path = resolve_opf_rel(item.get("href", ""))
            if full_path not in name_set:
                continue
            img_bytes = zf.read(full_path)
            try:
                with Image.open(io.BytesIO(img_bytes)) as img:
                    img.load()
                    if img.format != "PNG":
                        errors.append(
                            f"Image {full_path} expected PNG format, got {img.format!r}."
                        )
                    if img.mode != "L":
                        errors.append(
                            f"Image {full_path} must be 8-bit grayscale ('L'), got {img.mode!r}."
                        )
                    if full_path == cover_full:
                        if img.width > max_cover_w:
                            errors.append(
                                f"Cover image {full_path} width {img.width}px exceeds cover_max_width={max_cover_w}px."
                            )
                        if max(img.width, img.height) < 500:
                            errors.append(
                                f"Cover image {full_path} longest side ({max(img.width, img.height)}px) "
                                "is below Kindle's 500px minimum."
                            )
                    else:
                        if img.width > max_scene_w:
                            errors.append(
                                f"Scene image {full_path} width {img.width}px exceeds max_width={max_scene_w}px."
                            )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Failed to decode image {full_path}: {exc}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate compiled EPUB archives for universal touchscreen e-reader compatibility."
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
    parser.add_argument(
        "epubs",
        nargs="*",
        help="Optional explicit .epub paths to validate (overrides --lang discovery).",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    config = load_config(repo_root, args.config)
    paths = get_paths(repo_root, config)
    graph = load_graph(paths["graph_path"])
    image_cfg = config.get("image_processing", {})
    expected_start_scene = graph.get("start_scene")

    if args.epubs:
        targets = [Path(p).resolve() for p in args.epubs]
    else:
        try:
            langs = resolve_target_languages(paths["locales_dir"], args.lang)
        except (ValueError, FileNotFoundError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        template = config.get("output_filename_template", "{book_id}-{lang}.epub")
        targets = [
            paths["output_dir"] / template.format(book_id=graph["book_id"], lang=lang)
            for lang in langs
        ]

    print("=== Universal EPUB Compatibility Audit ===")
    failed = 0
    for epub_path in targets:
        errors = validate_epub_file(
            epub_path,
            image_cfg=image_cfg,
            expected_start_scene=expected_start_scene,
        )
        if errors:
            failed += 1
            print(f"[FAIL] {epub_path.name} ({len(errors)} error(s))", file=sys.stderr)
            for err in errors:
                print(f"  - {err}", file=sys.stderr)
        else:
            size_kb = epub_path.stat().st_size / 1024.0
            print(f"[PASS] {epub_path.name} ({size_kb:.1f} KB) — 0 errors")

    if failed:
        print(f"\nEPUB validation FAILED ({failed}/{len(targets)} file(s)).", file=sys.stderr)
        return 1

    print(f"\nEPUB validation PASSED ({len(targets)}/{len(targets)} file(s), 0 errors).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
