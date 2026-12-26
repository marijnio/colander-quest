# The Backyard Citadel — Stoic CYOA EPUB Engine (KOReader Edition)

![The Backyard Citadel](docs/images/banner.png)

A version-controlled Python EPUB engine that builds **The Backyard Citadel**, a playable Choose Your Own Adventure storybook for co-reading with a 6-year-old on a **6-inch Kobo Clara HD (monochrome E-Ink)** running **KOReader**.

Inspired by *Costume Quest* and practical Stoicism (zero lectures, zero jargon), **Luke** and **Sir Wobbles** (a dramatic pill-bug squire) cross the Dual-Reality Backyard Kingdom to return the Squirrel Queen's lost Marble Crown before the Great Sundown Horn (the porch dinner bell) rings.

---

## Download `v0.5.0` EPUBs (Illustrated Edition)

Ready to read right now? Grab the compiled, fully illustrated **v0.5.0** interactive EPUBs (13 borderless E-Ink spot vignettes + localized covers) from GitHub Releases:

- **English (*The Backyard Citadel*):** [Download `the-backyard-citadel-en.epub` (v0.5.0)](https://github.com/marijnio/colander-quest/releases/tag/v0.5.0)
- **Nederlands (*De Achtertuinburcht*):** [Download `the-backyard-citadel-nl.epub` (v0.5.0)](https://github.com/marijnio/colander-quest/releases/tag/v0.5.0)

Copy your preferred edition straight onto your Kobo Clara and open it with KOReader.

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

## Single-Screen KOReader Layout

Every scene stays between **65 and 90 words** so the illustration header (in v2), prose, and full-width tappable choice buttons fit cleanly on a single 6-inch screen without mid-scene page turns:

<p align="center">
  <img src="docs/images/kobo_preview.png" alt="KOReader Single-Screen Preview" width="420" />
</p>

- **One XHTML file per scene** — No accidental peeking ahead at later choices.
- **CREngine-safe CSS** — Zero Flexbox, zero Grid, zero color emojis; crisp block-level buttons (`a.choice-btn`) and monospace bracketed badges.
- **Spoiler-free TOC** — Only *Title Page*, *Note for Grown-Ups*, and *Start the Adventure*.
- **4 Co-Read Whispers** — Gentle, optional 1-sentence parent questions placed on pivotal scenes only.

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
│   └── images/              # Shared scene vignettes + cover.png (or cover_<lang>.png override)
├── styles/
│   └── koreader.css         # CREngine-safe block CSS (no Grid/Flexbox/emojis)
├── scripts/
│   ├── story_loader.py      # Shared config, locale discovery, cover override & merge helpers
│   ├── validate_graph.py    # Graph integrity, Stoic mechanics, locale parity & word-count audit
│   └── build_epub.py        # Compiles dist/the-backyard-citadel-<lang>.epub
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

3. **Build EPUBs for all locales (or one language):**
   ```bash
   python3 scripts/build_epub.py
   python3 scripts/build_epub.py --lang nl
   ```
   Compiled books are written to:
   - `dist/the-backyard-citadel-en.epub` (English)
   - `dist/the-backyard-citadel-nl.epub` (Dutch — *De Achtertuinburcht*)

---

## Multi-Language Support & Adding a New Language

The engine separates language-agnostic story structure (`story/graph.json`) from translations (`story/locales/<lang>.json`). Each language compiles into its own KOReader-optimized EPUB with proper `xml:lang`, `<dc:language>`, a distinct `<dc:identifier>`, and a localized spoiler-free TOC—so multiple editions coexist cleanly on the same Kobo Clara.

To add a new language (for example, French `fr`) with **zero Python code changes**:

1. Copy `story/locales/en.json` to `story/locales/fr.json` and update `"language": "fr"`, `"language_name"`, `metadata`, `badges`, `ui`, and all 21 `scenes` (keep every scene key, choice ID, `co_read_whisper`, and `image_alt` aligned with `story/graph.json`).
2. *(Optional)* Drop a localized cover image at `assets/images/cover_fr.png`. If omitted, the builder automatically falls back to `assets/images/cover.png`.
3. Validate and build:
   ```bash
   python3 scripts/validate_graph.py --lang fr
   python3 scripts/build_epub.py --lang fr
   ```
   `scripts/validate_graph.py` and the GitHub Release workflow automatically pick up every `*.json` file in `story/locales/`.

---

## Loading & Reading on Kobo Clara (KOReader)

1. Connect your Kobo Clara to your computer via USB.
2. Copy `dist/the-backyard-citadel-en.epub` and/or `dist/the-backyard-citadel-nl.epub` into your Kobo's books folder (for example, `Books/` or the root of the mounted Kobo drive).
3. Safely eject the Kobo and open the book in **KOReader**.

### Recommended KOReader Settings
- **Keep Embedded Styles ON:** Bottom menu → Style Tweaks / Document → ensure **Embedded style** is enabled so the tappable bordered choice buttons and whisper callouts render cleanly.
- **Hide Status Bars:** Top/Bottom menu → Status bar → disable the bottom status bar (or set to minimal) to maximize single-screen space on the 6-inch panel.
- **Back-Track Easily:** If your child wants to try the other choice, use KOReader's **Go Back** gesture (or tap the page-back history arrow) to jump right back to the previous decision screen.
- **No Spoilers:** Each scene lives in its own XHTML file and the Table of Contents lists only the Title Page, Note for Grown-Ups, and Start Adventure.

---

## Spot Illustrations (Included in `v0.5.0`)

Release `v0.5.0` ships with **13 borderless, text-free E-Ink spot vignettes** shared across every language—leaving the full backyard world to the reader's imagination—plus localized bookshelf covers (`assets/images/cover.png` for English and `assets/images/cover_nl.png` for Dutch):

<p align="center">
  <img src="assets/images/scene_01.png" alt="Sprinkler Hydra Spot Vignette" width="210" />
  &nbsp;&nbsp;&nbsp;
  <img src="assets/images/scene_08.png" alt="Eurasian Magpie Spot Vignette" width="210" />
  &nbsp;&nbsp;&nbsp;
  <img src="assets/images/scene_12.png" alt="Porch Dinner Bell Spot Vignette" width="210" />
</p>

To swap or add artwork for any language edition with **zero code changes**:

1. Review `art_bible` and each scene's `image.prompt` and `image.filename` inside `story/graph.json`.
   - Every prompt follows the **Dual-Reality Rule** (the fantasy creature visibly reveals the real backyard object underneath) with crisp black ink line art tuned for E-Ink.
2. Save your artwork files into `assets/images/` using the exact filenames listed in `story/graph.json` (e.g., `scene_01.png`, `scene_03.png`, ..., `scene_21_fail.png`). Scene spot-vignettes are text-free and automatically shared across every language.
3. For a localized cover image, place `assets/images/cover_<lang>.png` alongside the default `assets/images/cover.png`.
4. Re-run validation and the builder:
   ```bash
   python3 scripts/validate_graph.py
   python3 scripts/build_epub.py
   ```
   `build_epub.py` automatically detects any present image, resizes it with `Pillow`, optimizes it according to `config.json` (`"mode": "monochrome"` applies grayscale + contrast tuning for Kobo Clara HD; switch `"mode"` to `"colour"` for a +15% saturation boost on Clara Colour), embeds it into each language EPUB, and renders it centered above the scene prose.
