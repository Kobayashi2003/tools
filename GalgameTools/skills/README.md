# Galgame skills

## Choose an organizer

| Task | Entry point |
| --- | --- |
| Organize a publisher across works and releases | [galgame-company-organizer](organizer/galgame-company-organizer/SKILL.md) |
| Organize one work or release in the regular collection | [galgame-work-organizer](organizer/galgame-work-organizer/SKILL.md) |
| Organize works in the H-drive `抜きゲー` collection | [galgame-nukige-organizer](organizer/galgame-nukige-organizer/SKILL.md) |

For a standalone task, use the corresponding skill in the catalog. Collection-wide rules and destination parameters are in [AGENTS.md](AGENTS.md). Regular I-drive categories and paths are in the [collection layout](_shared/collection-layout.md).

The three organizers use the [per-work reporting format](_shared/organization-report.md) for progress and final results.

## Skill catalog

| Skill | What it does |
| --- | --- |
| [galgame-audio-organizer](audio/galgame-audio-organizer/SKILL.md) | Organizes local audio and disc images, maintains the catalog and missing-audio placeholders, and hands off verified paths and ownership. |
| [galgame-audio-release-review](audio/galgame-audio-release-review/SKILL.md) | Identifies audio releases and checks whether they contain the same complete audio. |
| [galgame-audio-artwork](audio/galgame-audio-artwork/SKILL.md) | Finds and organizes artwork for the matching release, then supplies images and evidence for placeholders and indexes. |
| [galgame-audio-availability](audio/galgame-audio-availability/SKILL.md) | Checks audio sources, official digital sales, and physical listings within the requested scope. |
| [galgame-audio-index](audio/galgame-audio-index/SKILL.md) | Maintains the audio index JSON and HTML, preserves manual labels, and refreshes saved listings. |
| [galgame-official-archive](archive/galgame-official-archive/SKILL.md) | Archives official BONUS materials and hands off official audio evidence, any staged WEB audio, and patch distribution details. |
| [galgame-patch-archive](archive/galgame-patch-archive/SKILL.md) | Archives patches for the matching release, preferring official downloads and checking 2DFan for gaps. |
| [galgame-save-archive](archive/galgame-save-archive/SKILL.md) | Finds and archives compatible full-unlock saves, checking Seiya before 2DFan. |
| [2dfan-resource-search](archive/2dfan-resource-search/SKILL.md) | Searches 2DFan's work entries and download listings for resources that match the requested release. |
| [2dfan-resource-download](archive/2dfan-resource-download/SKILL.md) | Obtains a confirmed 2DFan resource, handling login, points, direct downloads, and cloud shares. |
| [login-kf](login/login-kf/SKILL.md) | Verifies and refreshes the 绯月 forum session. |
| [login-pikpak](login/login-pikpak/SKILL.md) | Verifies and refreshes the PikPak Web Drive session. |
| [login-2dfan](login/login-2dfan/SKILL.md) | Verifies and refreshes the 2DFan session. |

## Script entry points

| Operation | Entry point | Instructions |
| --- | --- | --- |
| Generate an offline audio index | [build_index.py](audio/galgame-audio-index/scripts/build_index.py) | [Audio index layout](audio/galgame-audio-index/references/audio-index-layout.md) · [Index data and regeneration](audio/galgame-audio-index/references/index-data.md) |
| Refresh the status of saved listings | [refresh_offers.py](audio/galgame-audio-index/scripts/refresh_offers.py) | [Listing refresh](audio/galgame-audio-index/references/offer-refresh.md) |
| Verify or refresh a site session | [site_login.py](login/site_login.py) | [Site-login reference](login/site-logins.md) |

The [login implementation reference](login/site-logins.md#実装の構成) maps the shared session code and site-specific checks.

## Skill dependencies

The diagrams and the phase table show direct calls between skills. Node labels omit the common `galgame-` prefix. Solid arrows show the normal handoff. Dashed arrows show calls made when that phase is needed.

### Regular collection and index publishing

```mermaid
flowchart LR
    Company["company-organizer"] -->|Each work| Work["work-organizer"]
    Company -.->|Publish once| Index["audio-index"]
    Work -.->|Standalone index| Index
```

For a publisher request, the work organizer returns product- and edition-level results. The company organizer merges them and publishes each requested page once.

### Work and collection phases

| Called skill | Work organizer | Nukige organizer |
| --- | --- | --- |
| [galgame-official-archive](archive/galgame-official-archive/SKILL.md) | Official BONUS or evidence shared between phases | Official BONUS and release evidence |
| [galgame-patch-archive](archive/galgame-patch-archive/SKILL.md) | Patches in scope | Patches in scope |
| [galgame-save-archive](archive/galgame-save-archive/SKILL.md) | Full-unlock saves in scope | Full-unlock saves in scope |
| [galgame-audio-organizer](audio/galgame-audio-organizer/SKILL.md) | Local audio and placeholders | Local audio and image markers in `ALBUM`, mixed extras in `SPECIAL` |
| [galgame-audio-availability](audio/galgame-audio-availability/SKILL.md) | Requested source or sales research | — |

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

Both archive skills can call 2DFan search or download as needed. Patch archiving checks official releases first. Save archiving checks Seiya first. The archive skill selects and verifies candidates, and 2DFan download handles acquisition and the applicable point rules.
