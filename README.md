# The Backyard Citadel — Open-Source Interactive CYOA Ebook

![The Backyard Citadel](docs/images/banner.png)

A version-controlled Python EPUB engine that builds **The Backyard Citadel** (*De Achtertuinburcht*), a playable Choose Your Own Adventure storybook for co-reading with a 6-year-old on **any touchscreen e-reader** — tuned monochrome E-Ink first, with zero color display required.

Inspired by *Costume Quest* and practical Stoicism (zero lectures, zero jargon), **Luke** and **Sir Wobbles** (a dramatic pill-bug squire) cross the Dual-Reality Backyard Kingdom to return the Squirrel Queen's lost Marble Crown before the Great Sundown Horn (the porch dinner bell) rings.

---

## Download `v0.6.0` EPUBs (Universal E-Reader Edition)

Ready to read right now? Grab the compiled, fully illustrated **v0.6.0** interactive EPUB 3 files (13 borderless grayscale spot vignettes + localized covers, one universal `.epub` per language):

- **English (*The Backyard Citadel*):** [Download `the-backyard-citadel-en.epub` (Releases)](https://github.com/marijnio/colander-quest/releases/latest)
- **Nederlands (*De Achtertuinburcht*):** [Download `the-backyard-citadel-nl.epub` (Releases)](https://github.com/marijnio/colander-quest/releases/latest)

See [Loading & Reading on Your E-Reader](#loading--reading-on-your-e-reader) below for Kindle, Kobo, PocketBook, Tolino, Onyx Boox, KOReader, and mobile/desktop instructions.

---

## Device Requirements & Compatibility Matrix

- **Touchscreen required:** Players advance by tapping bordered choice buttons rather than turning pages.
- **Monochrome E-Ink first:** All artwork is crisp 8-bit grayscale line art with transparent backgrounds flattened over pure white—no color screen needed.
- **Standards verified:** Every push and release builds a single EPUB 3 per language (with EPUB 2 NCX & cover fallbacks) checked by [`scripts/validate_epub.py`](scripts/validate_epub.py) and strict **W3C EPUBCheck** (`--failonwarnings`).

| Platform / Reader | How to Load | Status |
| :--- | :--- | :--- |
| **Kobo (KOReader)** | USB copy `.epub` | Verified (Kobo Clara HD) |
| **Kobo (Stock Nickel / RMSDK / WebKit)** | USB copy `.epub` | EPUBCheck-verified · Community testing welcome |
| **Amazon Kindle (Send to Kindle / KFX / KF8)** | [Send to Kindle](https://www.amazon.com/sendtokindle) or Calibre | EPUBCheck-verified · Community testing welcome |
| **PocketBook** | USB copy `.epub` | EPUBCheck-verified · Community testing welcome |
| **Tolino** | USB copy `.epub` | EPUBCheck-verified · Community testing welcome |
| **Onyx Boox / Android E-Ink** | USB copy `.epub` | EPUBCheck-verified · Community testing welcome |
| **Phones, Tablets & Desktop** (Apple Books, Google Play Books, Thorium, Calibre) | Open `.epub` directly | EPUBCheck-verified · Community testing welcome |

Have another device? Open an issue or pull request with your device model, firmware/app version, and whether buttons, covers, and Dark Mode rendered cleanly!

---

## The 4 Costume-Power Virtues

Homemade kitchen-and-cardboard gear snaps into fantasy armor whenever Luke chooses a constructive Stoic response—never lecturing, always playful:

![Four Costume-Power Virtues](docs/images/costume_gears.png)

| Homemade Gear | Fantasy Hero | Virtue in Action |
| :--- | :--- | :--- |
| **`[COLANDER HELM]`** | **Silver Knight** | *Courage* — Stepping forward even when knees shake and speaking politely to intimidating guardians. |
| **`[BINOCULARS]`** | **Star-Seer** | *Wisdom* — Pausing to zoom in and test first impressions until scary monsters shrink into backyard objects. |
| **`[TOWEL CAPE]`** | **Peace-Keeper** | *Justice* — Helping stuck neighbors and offering fair trades instead of shouting or fighting. |
| **`[TURTLE SHELL]`** | **Steady Monk** | *Temperance* — Taking a cool-down breath and waiting out wild, uncontrollable backyard storms. |

**Real Stoic Consequences (No Telegraphed Labels):** Choices never advertise which button is "wrong"—in-world action badges like `[WOODEN SPOON]`, `[BIG SHOUT]`, or `[SPLASH THROUGH]` keep kids guessing. A first slip leads to a funny **Reset Node** with a second chance; doubling down on impulses or rushing in panic reaches one of three gentle **Quest Incomplete** endings at sundown (with a **`[TRY AGAIN]`** button to reflect and retry).

---

## Two-Page Scene Layout (Story + Choices)

Every scene stays between **65 and 90 words** and compiles into two consecutive XHTML5 spine files so choice buttons **never split across pages**, even at larger font sizes or with OpenDyslexic:

- **Page 1 — Story Page (`<scene_id>.xhtml`):** Monochrome spot illustration, optional ending kicker, scene title, story prose, and a subtle clickable turn-the-page cue (`Turn the page to choose →` / `Sla om om te kiezen →`).
- **Page 2 — Choices Page (`<scene_id>_choices.xhtml`):** Compact scene-title eyebrow, decision heading (*"What does Luke do?"* / *"Wat doet Luuk?"*), all bordered choice buttons grouped together with generous tap targets, and any `Co-Read Whisper` below the choices.

<p align="center">
  <img src="docs/images/ereader_preview.png" alt="E-Reader Preview" width="420" />
</p>

- **Separate spine files for Story & Choices** — Zero accidental peeking ahead, guaranteed page break even with Publisher CSS disabled, zero blank-page edge cases, and your e-reader's Back button returns straight to the Choices Page where you tapped.
- **Cross-engine block/inline CSS (`styles/ereader.css`)** — Zero Flexbox, zero Grid, zero fixed/absolute positioning, zero color emojis; choice buttons wrap `<a class="choice-btn">` inside `<p class="choice-item">` so borders and spacing hold across CREngine, Kindle KFX/KF8, Adobe RMSDK, WebKit, and Readium.
- **Dark Mode safe** — Omitted CSS 2.1 border colors inherit foreground text color automatically, giving black borders in light/sepia themes and light borders in Dark/Night Mode.
- **Respects reader typography** — No forced `font-family` or `line-height` on `body`, so readers can pick their preferred font (including **OpenDyslexic** for young readers) and line spacing.
- **EPUB 3 + EPUB 2 fallbacks** — Includes explicit UTF-8 XML declarations (protecting Send to Kindle), both `nav.xhtml` and `toc.ncx`, and both EPUB 3 `properties="cover-image"` and legacy `<meta name="cover">` tags.
- **Spoiler-free TOC** — Only *Title Page*, *Note for Grown-Ups*, and *Start the Adventure*.
- **4 Co-Read Whispers** — Gentle, optional 1-sentence parent questions placed on the Choices Page of pivotal scenes only.

---

## Story Flow Map (21 Nodes, 4 Victory Endings, 3 Quest Incomplete Endings)

```mermaid
flowchart TD
    S01["scene_01: The Marble Crown"]
    S02R["scene_02_reset: The Splashy Spoon Flip"]
    F1["scene_19_fail: INCOMPLETE — The Soggy Showdown"]
    S03["scene_03: The Flapping Sheet Giant (Whisper #1)"]
    S04["scene_04: Clothespins in the Sun"]
    S05["scene_05: March of the Silver Knight"]
    S06["scene_06: The Peace-Keeper's Rescue"]
    S07["scene_07: The Polite Bucket Knock"]
    S08["scene_08: The Sky-Griffin's Squawk (Whisper #2)"]
    S09["scene_09: The Feathered Guard"]
    S10A["scene_10a_reset: The Mulberry Bonk"]
    S10B["scene_10b_reset: The Tickly Twig Tangle"]
    F2["scene_20_fail: INCOMPLETE — Crown in the Treetops"]
    S12["scene_12: The Trade & Sundown Horn (Whisper #3)"]
    S13["scene_13: The Star-Seer's Rainbow Bridge (Whisper #4)"]
    S14["scene_14: Knights of the Mud Moat"]
    F3["scene_21_fail: INCOMPLETE — Stuck in the Mud Moat"]
    E1["scene_15: VICTORY — The Clever Star-Seer"]
    E2["scene_16: VICTORY — The Steady Explorer"]
    E3["scene_17: VICTORY — The Brave Silver Knight"]
    E4["scene_18: VICTORY — The Kind Peace-Keeper"]

    S01 -->|WOODEN SPOON| S02R
    S01 -->|TURTLE SHELL| S03
    S02R -->|RESET| S03
    S02R -->|KEEP SWATTING| F1
    S03 -->|BINOCULARS| S04
    S03 -->|COLANDER HELM| S05
    S04 -->|TOWEL CAPE| S06
    S04 -->|BINOCULARS| S07
    S05 -->|TOWEL CAPE| S06
    S05 -->|COLANDER HELM| S07
    S06 -->|TOWEL CAPE| S08
    S06 -->|TURTLE SHELL| S09
    S07 -->|BINOCULARS| S08
    S07 -->|COLANDER HELM| S09
    S08 -->|BIG SHOUT| S10A
    S08 -->|TOWEL CAPE| S12
    S09 -->|QUICK GRAB| S10B
    S09 -->|TURTLE SHELL| S12
    S10A -->|RESET| S12
    S10A -->|LOUD STOMP| F2
    S10B -->|RESET| S12
    S10B -->|LOUD STOMP| F2
    S12 -->|BINOCULARS| S13
    S12 -->|COLANDER HELM| S14
    S12 -->|SPLASH THROUGH| F3
    S13 -->|BINOCULARS| E1
    S13 -->|TURTLE SHELL| E2
    S14 -->|COLANDER HELM| E3
    S14 -->|TOWEL CAPE| E4

    F1 -.->|TRY AGAIN| S02R
    F2 -.->|TRY AGAIN| S08
    F3 -.->|TRY AGAIN| S12
    F1 -.->|PLAY AGAIN| S01
    F2 -.->|PLAY AGAIN| S01
    F3 -.->|PLAY AGAIN| S01
    E1 -.->|PLAY AGAIN| S01
    E2 -.->|PLAY AGAIN| S01
    E3 -.->|PLAY AGAIN| S01
    E4 -.->|PLAY AGAIN| S01
```

---

## Repository Structure

```text
.
├── .github/
│   └── workflows/
│       ├── ci.yml           # Validates graph, builds EPUBs, runs validate_epub.py & W3C EPUBCheck
│       └── release.yml      # Same checks + attaches release EPUBs on version tags
├── README.md
├── requirements.txt
├── config.json
├── docs/
│   └── images/              # README showcase artwork (kept separate from EPUB assets)
├── story/
│   ├── graph.json           # Language-agnostic 21-node topology, badges, art_bible & prompts
│   └── locales/
│       ├── en.json          # English edition (The Backyard Citadel — Luke & Sir Wobbles)
│       └── nl.json          # Dutch edition (De Achtertuinburcht — Luuk & Wiebeltje)
├── assets/
│   └── images/              # Shared monochrome vignettes + cover.png (or cover_<lang>.png override)
├── styles/
│   └── ereader.css          # Universal Dark-Mode-safe block/inline CSS (no Grid/Flexbox)
├── scripts/
│   ├── story_loader.py      # Shared config, locale discovery, cover override & merge helpers
│   ├── validate_graph.py    # Graph integrity, Stoic mechanics, locale parity & word-count audit
│   ├── build_epub.py        # Compiles normalized EPUB 3 (+ EPUB 2 fallbacks) to dist/
│   └── validate_epub.py     # Audits archive layout, OPF/NCX/NAV, CSS, links & grayscale PNGs
└── dist/                    # Compiled EPUB output (gitignored except .gitkeep)
```

---

## Quick Start

1. **Create a virtual environment and install dependencies:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Validate the story graph and all locales (or one language):**
   ```bash
   python3 scripts/validate_graph.py
   python3 scripts/validate_graph.py --lang nl
   ```

3. **Build and validate EPUBs for all locales (or one language):**
   ```bash
   python3 scripts/build_epub.py
   python3 scripts/validate_epub.py
   ```
   Compiled books are written to:
   - `dist/the-backyard-citadel-en.epub` (English)
   - `dist/the-backyard-citadel-nl.epub` (Dutch — *De Achtertuinburcht*)

4. *(Optional)* Run official **W3C EPUBCheck** locally if you have Java installed:
   ```bash
   for epub in dist/*.epub; do java -jar path/to/epubcheck.jar --failonwarnings "$epub"; done
   ```

---

## Multi-Language Support & Adding a New Language

The engine separates language-agnostic story structure (`story/graph.json`) from translations (`story/locales/<lang>.json`). Each language compiles into its own standards-compliant EPUB with proper `xml:lang`, `lang`, `<dc:language>`, a distinct `<dc:identifier>`, and a localized spoiler-free TOC—so multiple editions coexist cleanly on the same device.

To add a new language (for example, French `fr`) with **zero Python code changes**:

1. Copy `story/locales/en.json` to `story/locales/fr.json` and update `"language": "fr"`, `"language_name"`, `metadata`, `badges`, `ui` (including `toc_heading`), and all 21 `scenes` (keep every scene key, choice ID, `co_read_whisper`, and `image_alt` aligned with `story/graph.json`).
2. *(Optional)* Drop a localized cover image at `assets/images/cover_fr.png`. If omitted, the builder automatically falls back to `assets/images/cover.png`.
3. Validate and build:
   ```bash
   python3 scripts/validate_graph.py --lang fr
   python3 scripts/build_epub.py --lang fr
   python3 scripts/validate_epub.py --lang fr
   ```
   `scripts/validate_graph.py`, `scripts/validate_epub.py`, CI, and the GitHub Release workflow automatically pick up every `*.json` file in `story/locales/`.

---

## Loading & Reading on Your E-Reader

### Amazon Kindle (Send to Kindle or Calibre)
- **Fastest:** Go to [amazon.com/sendtokindle](https://www.amazon.com/sendtokindle), drag and drop `the-backyard-citadel-en.epub` (or `-nl.epub`), and sync your Kindle over Wi-Fi. Amazon automatically converts the clean EPUB 3 into Kindle format (KFX) with working links and cover thumbnails.
- **Alternative:** Import into **Calibre** and transfer via USB.

### Kobo, PocketBook, Tolino & Onyx Boox
1. Connect your e-reader via USB.
2. Copy `the-backyard-citadel-en.epub` and/or `the-backyard-citadel-nl.epub` into your device's books folder (for example, `Books/` or the root drive).
3. Safely eject and open the book.

*Optional KOReader tips:* Keep **Embedded style** enabled, hide the top/bottom status bars for extra breathing room on 6-inch screens, and use the link-history **Go Back** gesture to jump back to the previous decision screen.

### Phones, Tablets & Desktop
Open the `.epub` directly in **Apple Books**, **Google Play Books**, **Thorium Reader**, or **Calibre E-book Viewer**.

### Universal Reading Tips
- **Read, turn, then tap** — Read the story page aloud, swipe forward (or tap the turn-the-page cue) to reveal all choices together, then tap a bordered choice button instead of swiping past the choices.
- **Keep publisher styles ON** if your reader has a toggle, so bordered buttons stay framed.
- **Use any comfortable font size** — Because choices always live on their own dedicated page, buttons never split across screens even with larger text or OpenDyslexic.
- **Back-track anytime** — Swipe back one page to re-read the current scene, use your reader's Back link bar/gesture to jump straight back to the previous Choices Page, or use the spoiler-free Table of Contents.

---

## Spot Illustrations (Monochrome E-Ink Pipeline)

The repo ships with **13 borderless, text-free monochrome spot vignettes** shared across every language—leaving the full backyard world to the reader's imagination—plus localized bookshelf covers (`assets/images/cover.png` for English and `assets/images/cover_nl.png` for Dutch):

<p align="center">
  <img src="assets/images/scene_01.png" alt="Sprinkler Hydra Spot Vignette" width="210" />
  &nbsp;&nbsp;&nbsp;
  <img src="assets/images/scene_08.png" alt="Eurasian Magpie Spot Vignette" width="210" />
  &nbsp;&nbsp;&nbsp;
  <img src="assets/images/scene_12.png" alt="Porch Dinner Bell Spot Vignette" width="210" />
</p>

To swap or add artwork for any language edition with **zero code changes**:

1. Review `art_bible` and each scene's `image.prompt` and `image.filename` inside `story/graph.json`.
   - Every prompt follows the **Dual-Reality Rule** (the fantasy creature visibly reveals the real backyard object underneath) with crisp black ink line art tuned for monochrome E-Ink.
2. Save your artwork files into `assets/images/` using the exact filenames listed in `story/graph.json` (e.g., `scene_01.png`, `scene_03.png`, ..., `scene_21_fail.png`). Scene spot-vignettes are text-free and automatically shared across every language.
3. For a localized cover image, place `assets/images/cover_<lang>.png` alongside the default `assets/images/cover.png`.
4. Re-run validation and the builder:
   ```bash
   python3 scripts/validate_graph.py
   python3 scripts/build_epub.py
   python3 scripts/validate_epub.py
   ```
   `build_epub.py` automatically detects any present image, resizes it with `Pillow` (`max_width` for vignettes, `cover_max_width` for covers in `config.json`), flattens transparency over pure white, converts it to 8-bit grayscale (`L`) with contrast tuning (`contrast: 1.15`), and embeds it as an optimized PNG.
