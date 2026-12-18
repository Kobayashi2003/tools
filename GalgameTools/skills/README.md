# Galgame collection skills

Organize visual novels by release, verify local files and track missing audio across collections.

[Architecture](#skill-dependencies) · [Organizers](#choose-an-organizer) · [Archive](#archive) · [Audio](#audio) · [Login](#login) · [Rules](#shared-rules) · [Tools](#script-entry-points) · [Tests](#verification)

## Skill dependencies

The four modules contain **18 skills**. The diagram groups related tasks to show how a request moves through the system. Dashed arrows indicate optional site access.

```mermaid
flowchart TB
    subgraph O["01 · Organizer"]
        C["Company"] -->|Each work| R["Regular collection"]
        N["Nukige collection"]
    end
    R --> Shared["Common tasks"]
    N --> Shared
    R --> Extra["Regular collection only"]
    Shared --> A["02 · Archive<br/>Game files and release search<br/>Official extras, patches and saves"]
    Shared --> B["03 · Audio<br/>Catalog and edition review<br/>Artwork and local files"]
    Extra --> D["03 · Audio<br/>Sources and sales<br/>Index publishing"]
    A -.-> F["04 · Login<br/>2DFan"]
    A -.-> K["04 · Login<br/>KF"]
    D -.-> K
    D -.-> P["04 · Login<br/>PikPak"]

    classDef task fill:#e9f1fc,stroke:#6690c4,color:#1c3859
    classDef service fill:#e1f3ef,stroke:#4f9989,color:#15483d
    classDef auth fill:#f4ecfa,stroke:#a68abb,color:#483056
    class C,R,N task
    class A,B,D service
    class F,K,P auth
```

## Choose an organizer

| Scope | Entry point | Responsibility |
| --- | --- | --- |
| Publisher catalog | [galgame-company-organizer](organizer/galgame-company-organizer/SKILL.md) | Inventory works and editions, delegate each work to Regular, then publish each requested index once. |
| Selected works or releases | [galgame-regular-organizer](organizer/galgame-regular-organizer/SKILL.md) | Coordinate requested phases and publish the index for direct requests. |
| `抜きゲー` collection or staging folder | [galgame-nukige-organizer](organizer/galgame-nukige-organizer/SKILL.md) | Keep audio and image markers in `ALBUM` and mixed extras in `SPECIAL`. Skip audio availability and index publishing. |

For one operation, open the relevant skill below. The last column lists the skills it can call. Local-only requests stay offline.

### Archive

| Skill | Responsibility | Calls |
| --- | --- | --- |
| [galgame-media-archive](archive/galgame-media-archive/SKILL.md) | Verify and place disc sets, downloaded game files and disc materials. | — |
| [galgame-release-search](archive/galgame-release-search/SKILL.md) | List all matching GGBases magnets for user selection. Check KF shares when needed. | KF login |
| [galgame-official-archive](archive/galgame-official-archive/SKILL.md) | Archive official BONUS materials and return audio and patch evidence to the organizer. | — |
| [galgame-patch-archive](archive/galgame-patch-archive/SKILL.md) | Match patches by release. Check the publisher, VNDB and both 2DFan routes. | 2DFan search and download |
| [galgame-save-archive](archive/galgame-save-archive/SKILL.md) | Verify full-unlock saves, starting with Seiya. | 2DFan search and download |
| [2dfan-resource-search](archive/2dfan-resource-search/SKILL.md) | Search work pages and download listings separately. | 2DFan login |
| [2dfan-resource-download](archive/2dfan-resource-download/SKILL.md) | Check points and permissions, then retrieve a confirmed file or verify its share. | 2DFan login |

### Audio

| Skill | Responsibility | Calls |
| --- | --- | --- |
| [galgame-audio-organizer](audio/galgame-audio-organizer/SKILL.md) | Match local files to products, record ownership and maintain missing-item markers. | Edition review, artwork |
| [galgame-audio-release-review](audio/galgame-audio-release-review/SKILL.md) | Identify editions and verify whether their complete audio matches. | — |
| [galgame-audio-artwork](audio/galgame-audio-artwork/SKILL.md) | Select matching covers, disc images and booklets for the collection and index. | Edition review |
| [galgame-audio-availability](audio/galgame-audio-availability/SKILL.md) | Check audio sources, physical listings and authorized digital sales. | Edition review, KF and PikPak login |
| [galgame-audio-index](audio/galgame-audio-index/SKILL.md) | Build offline HTML from JSON, preserve manual labels and refresh listings. | Artwork |

### Login

| Skill | Successful session check |
| --- | --- |
| [login-kf](login/login-kf/SKILL.md) | The KF forum shows an authenticated account. |
| [login-pikpak](login/login-pikpak/SKILL.md) | Web Drive returns a valid file list. |
| [login-2dfan](login/login-2dfan/SKILL.md) | The 2DFan account menu offers sign-out. |

## Shared rules

| Reference | Use it for |
| --- | --- |
| [AGENTS.md](AGENTS.md) · [Collection layout](_shared/collection-layout.md) | Scope, destination parameters, naming and protected paths |
| [Organization report](_shared/organization-report.md) | Per-work collection and audio checklists, site coverage and outstanding items |
| [Audio sites](audio/review-sites.json) · [Index schema](audio/galgame-audio-index/references/index-data.md#調査先と表示) | Required sites by phase and evidence for each result |
| [KF resources](_shared/kf-resources.md) | Post access, KFB accounting and share verification |
| [Wayback Machine](archive/references/wayback.md) · [Official downloads](archive/galgame-official-archive/references/download.md) | Recovering historical pages and verifying files |

**Coverage rule.** Check every site in scope. Only a complete GGBases search with suitable links or a verified Seiya save can end a search before its fallback. If both sites were requested, check both. Record blocked sites as incomplete.

## Script entry points

Use Python 3.10+ for the offline builder. Browser tools use uv, Playwright and installed Chrome. Login storage requires Windows.

| Operation | Entry point | Instructions |
| --- | --- | --- |
| Search titles and read the Magnet links for matching IDs | [ggbases.py](archive/galgame-release-search/scripts/ggbases.py) | [Candidate search](archive/galgame-release-search/SKILL.md#検索ツール) |
| Generate an offline audio index | [build_index.py](audio/galgame-audio-index/scripts/build_index.py) | [Audio index layout](audio/galgame-audio-index/references/audio-index-layout.md) · [Index data and regeneration](audio/galgame-audio-index/references/index-data.md) |
| Refresh the status of saved listings | [refresh_offers.py](audio/galgame-audio-index/scripts/refresh_offers.py) | [Listing refresh](audio/galgame-audio-index/references/offer-refresh.md) |
| Verify or refresh a site session | [site_login.py](login/site_login.py) | [Site-login reference](login/site-logins.md) |

The [login implementation reference](login/site-logins.md#実装の構成) maps the shared session code and site-specific checks.

[review.js](audio/galgame-audio-index/assets/review.js) evaluates coverage. [offer_links.py](audio/galgame-audio-index/scripts/offer_links.py) recognizes supported product links and [offer_check.py](audio/galgame-audio-index/scripts/offer_check.py) checks their listing status.

## Verification

Run from `skills/`.

```powershell
uv run --no-project --with playwright python -m unittest discover -s audio/galgame-audio-index/tests
uv run --no-project --with playwright python -m unittest discover -s archive/galgame-release-search/tests
```

Browser tests use installed Chrome with local fixtures and an isolated profile. The tests cover search pagination, blocked pages, link validation, index controls and the local refresh service. They do not use collection or account data.
