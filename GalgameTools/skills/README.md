# Galgame skills

## Choose an organizer

| Task | Entry point |
| --- | --- |
| Organize a publisher across works and releases | [galgame-company-organizer](organizer/galgame-company-organizer/SKILL.md) |
| Organize specified works or releases in the regular collection | [galgame-regular-organizer](organizer/galgame-regular-organizer/SKILL.md) |
| Organize `抜きゲー` works, including a designated staging folder | [galgame-nukige-organizer](organizer/galgame-nukige-organizer/SKILL.md) |

Use the collection type first. The publisher workflow covers regular collections. For a single operation, use the corresponding skill directly. Collection-wide rules and destination parameters are in [AGENTS.md](AGENTS.md). Regular I-drive categories and paths are in the [collection layout](_shared/collection-layout.md).

For each work, the three organizers produce [two checklists](_shared/organization-report.md) with per-site results. Record the requested sites before starting. Check all relevant GGBases results before skipping KF. A suitable Seiya save can skip 2DFan after verification. When the user requests both sites, check both. All other phases check every site in scope. A blocked site remains open.

- [Audio site list](audio/review-sites.json) supplies the standard sites for identification, artwork, sources, listings and digital shops. The [index schema](audio/galgame-audio-index/references/index-data.md#調査先と表示) explains scope overrides and missing evidence.
- [KF resource rules](_shared/kf-resources.md) cover post access, KFB accounting and share verification for both games and audio.
- [Wayback Machine](archive/references/wayback.md) covers historical official pages and files. [Official downloads](archive/galgame-official-archive/references/download.md) cover file transfer and validation.

## Skill catalog

| Skill | What it does |
| --- | --- |
| [galgame-media-archive](archive/galgame-media-archive/SKILL.md) | Checks and places local disc sets, downloads, extracted game files and disc materials by release. |
| [galgame-release-search](archive/galgame-release-search/SKILL.md) | Presents all relevant GGBases magnets and titles for user selection. Checks KF posts and shares when needed. |
| [galgame-audio-organizer](audio/galgame-audio-organizer/SKILL.md) | Organizes local audio and disc images, maintains the catalog and missing-audio placeholders, and hands off verified paths and ownership. |
| [galgame-audio-release-review](audio/galgame-audio-release-review/SKILL.md) | Identifies audio releases and checks whether they contain the same complete audio. |
| [galgame-audio-artwork](audio/galgame-audio-artwork/SKILL.md) | Finds and organizes artwork for the matching release, then supplies images and evidence for placeholders and indexes. |
| [galgame-audio-availability](audio/galgame-audio-availability/SKILL.md) | Checks audio sources, official digital sales, and physical listings within the requested scope. |
| [galgame-audio-index](audio/galgame-audio-index/SKILL.md) | Maintains the audio index JSON and HTML, preserves manual labels, and refreshes saved listings. |
| [galgame-official-archive](archive/galgame-official-archive/SKILL.md) | Archives official BONUS materials and hands off official audio evidence, any staged WEB audio, and patch distribution details. |
| [galgame-patch-archive](archive/galgame-patch-archive/SKILL.md) | Archives patches for the matching release, preferring official downloads and checking both 2DFan routes and VNDB. |
| [galgame-save-archive](archive/galgame-save-archive/SKILL.md) | Finds and archives compatible full-unlock saves, checking Seiya before 2DFan. |
| [2dfan-resource-search](archive/2dfan-resource-search/SKILL.md) | Searches 2DFan's work entries and download listings for resources that match the requested release. |
| [2dfan-resource-download](archive/2dfan-resource-download/SKILL.md) | Obtains a confirmed 2DFan resource, handling login, points, direct downloads, and cloud shares. |
| [login-kf](login/login-kf/SKILL.md) | Verifies and refreshes the 绯月 forum session. |
| [login-pikpak](login/login-pikpak/SKILL.md) | Verifies and refreshes the PikPak Web Drive session. |
| [login-2dfan](login/login-2dfan/SKILL.md) | Verifies and refreshes the 2DFan session. |

## Script entry points

Use Python 3.10+ for the offline builder. Browser tools use uv, Playwright and installed Chrome. Login storage requires Windows.

| Operation | Entry point | Instructions |
| --- | --- | --- |
| Search titles and read the Magnet links for matching IDs | [ggbases.py](archive/galgame-release-search/scripts/ggbases.py) | [Candidate search](archive/galgame-release-search/SKILL.md#検索ツール) |
| Generate an offline audio index | [build_index.py](audio/galgame-audio-index/scripts/build_index.py) | [Audio index layout](audio/galgame-audio-index/references/audio-index-layout.md) · [Index data and regeneration](audio/galgame-audio-index/references/index-data.md) |
| Refresh the status of saved listings | [refresh_offers.py](audio/galgame-audio-index/scripts/refresh_offers.py) | [Listing refresh](audio/galgame-audio-index/references/offer-refresh.md) |
| Verify or refresh a site session | [site_login.py](login/site_login.py) | [Site-login reference](login/site-logins.md) |

The [login implementation reference](login/site-logins.md#実装の構成) maps the shared session code and site-specific checks.

## Skill dependencies

The diagrams and the phase table show calls between skills. Links to shared rules are documentation references. Node labels omit the common `galgame-` prefix. Solid arrows show the normal handoff. Dashed arrows show calls made when that phase is needed.

### Regular collection and index publishing

```mermaid
flowchart LR
    Company["company-organizer"] -->|Each work| Regular["regular-organizer"]
    Company -.->|Publish once| Index["audio-index"]
    Regular -.->|Direct request| Index
```

For a publisher request, the regular organizer returns product- and edition-level results. The company organizer merges them and publishes each requested page once.

### Collection phases

| Called skill | Regular organizer | Nukige organizer |
| --- | --- | --- |
| [galgame-media-archive](archive/galgame-media-archive/SKILL.md) | Local game files and physical media | Same, within the work folder |
| [galgame-release-search](archive/galgame-release-search/SKILL.md) | Missing release or requested search | Same, independently of audio research |
| [galgame-official-archive](archive/galgame-official-archive/SKILL.md) | Official BONUS or evidence shared between phases | Official BONUS and release evidence |
| [galgame-patch-archive](archive/galgame-patch-archive/SKILL.md) | Patches in scope | Patches in scope |
| [galgame-save-archive](archive/galgame-save-archive/SKILL.md) | Full-unlock saves in scope | Full-unlock saves in scope |
| [galgame-audio-organizer](audio/galgame-audio-organizer/SKILL.md) | Local audio and placeholders | Local audio and image markers in `ALBUM`, mixed extras in `SPECIAL` |
| [galgame-audio-availability](audio/galgame-audio-availability/SKILL.md) | Requested source or sales research | — |

### Local game files and missing releases

```mermaid
flowchart LR
    Entry["regular-organizer or nukige-organizer"] -.->|Local files| Media["media-archive"]
    Entry -.->|Missing release or search request| Search["release-search"]
    Search -.->|KF posts| Login["login-kf"]
```

Official material, audio and patch findings go back to the organizer for handoff. Both organizers return game candidates for selection.

### Audio, artwork, and site logins

```mermaid
flowchart LR
    Organizer["audio-organizer"] -.-> Edition["audio-release-review"]
    Organizer -.-> Artwork["audio-artwork"]
    Index["audio-index"] -.-> Artwork
    Artwork -.-> Edition
    Availability["audio-availability"] -.-> Edition
    Availability -.-> KF["login-kf"]
    Availability -.-> PikPak["login-pikpak"]
```

Edition review verifies the product and release. Artwork supplies matched images, and the audio organizer records ownership and placement. Availability returns source and sales results. The index combines those records for publication.

### Patches, saves, and 2DFan

```mermaid
flowchart LR
    Archives["patch-archive<br/>save-archive"] -.-> Search["2dfan-resource-search"]
    Archives -.-> Download["2dfan-resource-download"]
    Search -.-> Login["login-2dfan"]
    Download -.-> Login
```

Patch research checks the publisher, VNDB and both 2DFan routes even when an official patch exists. For saves, check Seiya first. The archive skills choose compatible files and verify the results. The download skill handles payment and retrieval.

## Verification

Run from `skills/`.

```powershell
uv run --no-project --with playwright python -m unittest discover -s audio/galgame-audio-index/tests
uv run --no-project --with playwright python -m unittest discover -s archive/galgame-release-search/tests
```

Browser tests use installed Chrome with local fixtures and an isolated profile. The tests cover search pagination, blocked pages, link validation, index controls and the local refresh service. They do not use collection or account data.

[review.js](audio/galgame-audio-index/assets/review.js) evaluates coverage. [offer_links.py](audio/galgame-audio-index/scripts/offer_links.py) recognizes supported product links and [offer_check.py](audio/galgame-audio-index/scripts/offer_check.py) checks their listing status.
