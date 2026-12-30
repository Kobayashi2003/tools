# Galgame collection skills

Organize visual novels by release, verify local files and track missing media across collections.

[Architecture](#skill-dependencies) · [Organizers](#choose-an-organizer) · [Audit](#collection-audit) · [Archive](#archive) · [Media](#media) · [Login](#login) · [Rules](#shared-rules) · [Paths](#path-configuration) · [Tools](#script-entry-points) · [Tests](#verification)

## Skill dependencies

The three organizers coordinate collection and final checks. A direct audit is read-only. [Backup](#standalone-backup) runs independently. Dashed arrows indicate optional site access.

```mermaid
flowchart TB
    subgraph O["01 · Organizer"]
        C["Company"] -->|Each work| R["Regular collection"]
        N["Nukige collection"]
    end
    U["Collection request"] --> O
    U --> V["06 · Backup<br/>Plan · verify · restore"]
    O --> Q["05 · Final audit<br/>Work folders · shared files · updated indexes"]
    R --> Shared["Common tasks"]
    N --> Shared
    R --> Extra["Regular collection only"]
    Shared --> A["02 · Archive<br/>Game files and release search<br/>Official extras, patches and saves"]
    Shared --> B["03 · Media<br/>Catalog and edition review<br/>Artwork and local files"]
    Extra --> D["03 · Media<br/>Sources and sales<br/>Index publishing"]
    A -.-> F["04 · Login<br/>2DFan"]
    A -.-> K["04 · Login<br/>KF"]
    D -.-> K
    D -.-> P["04 · Login<br/>PikPak"]

    classDef task fill:#e9f1fc,stroke:#6690c4,color:#1c3859
    classDef service fill:#e1f3ef,stroke:#4f9989,color:#15483d
    classDef auth fill:#f4ecfa,stroke:#a68abb,color:#483056
    class C,R,N task
    class A,B,D,V,Q service
    class F,K,P auth
```

## Choose an organizer

| Scope | Entry point | Responsibility |
| --- | --- | --- |
| Developer catalog | [galgame-company-organizer](organizer/galgame-company-organizer/SKILL.md) | Inventory works and editions, delegate each work to Regular, then publish each requested index once. |
| Selected works or releases | [galgame-regular-organizer](organizer/galgame-regular-organizer/SKILL.md) | Coordinate requested phases and publish the index for direct requests. |
| `抜きゲー` collection or staging folder | [galgame-nukige-organizer](organizer/galgame-nukige-organizer/SKILL.md) | Keep audio and image markers in `ALBUM` and other media in `SPECIAL`. Skip availability and index publishing. |

For a regular [boxed set](organizer/galgame-regular-organizer/references/collection-box.md), retain the complete release and verify separate copies of bundled items in the developer folders. Use `--box` for the game audit and `--box-media` for the [short item names](media/references/audits.md).

Local-only requests stay offline. The Archive and Media tables list calls between skills.

### Collection audit

[galgame-collection-audit](audit/galgame-collection-audit/SKILL.md) checks the final layout against the selected edition and placement records. Regular and Nukige check individual works. Company checks the shared folders and consolidated index once. The audit reuses [media checks](media/references/audits.md) and reports exclusions separately from results.

[Private developer rules](_shared/layout/collection-overrides.md) apply across organization, audits and new backups. Keep whole-developer exclusions in `_shared/.local/exclusions.toml`. Use one [Markdown profile](_shared/layout/collection-overrides.example.md) per developer under `_shared/.local/overrides/` for special grouping, indivisible products and handling notes. Both locations stay out of Git.

### Archive

| Skill | Responsibility | Calls |
| --- | --- | --- |
| [galgame-game-archive](archive/galgame-game-archive/SKILL.md) | Verify and place game installers, main discs, serials and disc materials. Maintain [missing or unneeded game markers](_shared/layout/collection-layout.md#本体の収集対象とマーカー). | — |
| [galgame-release-search](archive/galgame-release-search/SKILL.md) | List all matching GGBases magnets for user selection. Check KF shares when needed. | KF login |
| [galgame-official-archive](archive/galgame-official-archive/SKILL.md) | Archive official BONUS materials and return media and patch evidence to the organizer. | — |
| [galgame-patch-archive](archive/galgame-patch-archive/SKILL.md) | Match patches by release. Check official sources, VNDB and both 2DFan routes. | 2DFan search and download |
| [galgame-save-archive](archive/galgame-save-archive/SKILL.md) | Verify full-unlock saves, starting with Seiya. | 2DFan search and download |
| [2dfan-resource-search](archive/2dfan-resource-search/SKILL.md) | Search work pages and download listings separately. | 2DFan login |
| [2dfan-resource-download](archive/2dfan-resource-download/SKILL.md) | Check points and permissions, then retrieve a confirmed file or verify its share. | 2DFan login |

### Media

| Skill | Responsibility | Calls |
| --- | --- | --- |
| [galgame-media-organizer](media/galgame-media-organizer/SKILL.md) | Classify audio and other media together, preserve complete products, track usable extras and mark missing items. | Edition review, artwork |
| [galgame-media-release-review](media/galgame-media-release-review/SKILL.md) | Identify editions and verify whether all their contents match. | — |
| [galgame-media-artwork](media/galgame-media-artwork/SKILL.md) | Select matching covers, disc images and booklets for the collection and index. | Edition review |
| [galgame-media-availability](media/galgame-media-availability/SKILL.md) | Check listings and digital sales for both sections, plus sources for audio content. | Edition review, KF and PikPak login |
| [galgame-media-index](media/galgame-media-index/SKILL.md) | Build offline HTML from JSON, preserve manual labels and refresh listings. | Artwork |

### Login

| Skill | Successful session check |
| --- | --- |
| [login-kf](login/login-kf/SKILL.md) | The KF forum shows an authenticated account. |
| [login-pikpak](login/login-pikpak/SKILL.md) | Web Drive returns a valid file list. |
| [login-2dfan](login/login-2dfan/SKILL.md) | 2DFan shows sign-out or account settings with no sign-in link. |

## Standalone backup

[galgame-collection-backup](backup/galgame-collection-backup/SKILL.md) runs directly on local collections. It has no organizer dependencies. Each developer has two flat destinations, `メディア` and `書籍`. The catalog preserves the original paths for restore. See the [backup guide](backup/galgame-collection-backup/references/commands.md) for index inputs, RAR requirements, and restore tests.

## Shared rules

Under `_shared/`, `layout/` defines collection paths, `references/` holds cross-skill rules and `scripts/` provides shared Python tools. Keep machine configuration and the local age-confirmation record in `.local/`. Login sessions stay with the login tools.

| Reference | Use it for |
| --- | --- |
| [AGENTS.md](AGENTS.md) · [Collection layout](_shared/layout/collection-layout.md) | Scope, destination parameters, naming and protected paths |
| [Site access](_shared/references/site-access.md) · [Investigation progress](_shared/references/investigation-progress.md) | Check filters, record incomplete pages and resume work without repeating completed actions |
| [Media classification](media/references/classification.md) · [Names and DLsite IDs](media/references/naming.md) · [Usable extras](media/references/extraction.md) | Route the original once and verify separate patches and bonus games |
| [Media searches](media/references/search-guidelines.md) · [Edition comparison](media/galgame-media-release-review/references/edition-comparison.md) | Discover products independently of existing markers and establish which recordings match |
| [Patch scope](archive/galgame-patch-archive/references/classification.md) · [Package naming](archive/galgame-patch-archive/references/naming.md) | Decide what to collect and how to keep independent packages |
| [Archive retention](AGENTS.md#original-release-archives) · [Distribution notices](AGENTS.md#distribution-notices) | Local cleanup permissions, verification requirements and files to preserve |
| [Organization report](_shared/references/organization-report.md) | Per-work collection and media checklists, site coverage and outstanding items |
| [Media sites](media/review-sites.json) · [Index schema](media/galgame-media-index/references/index-data.md#調査先と表示) | Required sites by phase and evidence for each result |
| [KF resources](_shared/references/kf-resources.md) | Post access, KFB accounting and share verification |
| [Wayback Machine](archive/references/wayback.md) · [Official downloads](archive/galgame-official-archive/references/download.md) | Recovering historical pages and verifying files |

**Media.** Review sections 2 and 3 together. Classify the product once, then tag each independent part using [the shared vocabulary](media/categories.json). The [site matrix](media/review-sites.json) lists common checks and additional audio checks. Use [the migration checklist](media/galgame-media-index/references/index-data.md#既存目録の移行) before switching an existing catalog.

**Coverage rule.** Check every site in scope. Only a complete GGBases search with suitable links or a verified Seiya save can end a search before its fallback. If both sites were requested, check both. Record blocked sites as incomplete.

## Path configuration

Run commands from `skills/` with Python 3.11 or later. The [layout](_shared/layout/collection-layout.md) defines the folders beneath your local roots. Use absolute parent directories with forward slashes, including for UNC shares.

Copy the [example](_shared/layout/paths.example.toml) to `_shared/.local/paths.toml` and fill in the required roots. Git ignores this directory. Environment-only setups can skip this file.

| Local key under `[roots]` | Environment override | Used for |
| --- | --- | --- |
| `collection` | `GALGAME_COLLECTION_ROOT` | Regular collections, combined media index and protected live saves |
| `nukige` | `GALGAME_NUKIGE_ROOT` | Work folders without a developer level |
| `workspace` | `GALGAME_WORKSPACE_ROOT` | Research records and temporary extractions |

A supplied destination or verified existing folder takes precedence. Only configure the roots you need. An empty environment override fails explicitly. For a single staging job, pass its destination directly instead of changing a root. An explicit staging location never changes the configured live-save location.

```powershell
python -B _shared/scripts/paths.py --filename 'A/B: Side?'
python -B _shared/scripts/paths.py collection.partial
python -B _shared/scripts/paths.py '@skill:galgame-media-organizer'
python -B _shared/scripts/paths.py '@skills/_shared/layout/collection-layout.md'
$library = python -B _shared/scripts/paths.py collection.complete
python -B _shared/scripts/paths.py pcGamePathTemplate --base "$library" --field developer=SMEE
```

For a specific title within a set, add `--field member=Title` to a game medium or patch path. Omit it for a shared disc or a set-wide patch.

Use the original VNDB developer name for `developer`. The resolver [converts forbidden characters](_shared/layout/collection-layout.md#保存名の変換) in names automatically. Use `--filename` for a single name. The last command leaves the release date and title as fields for the organizer. Use `--base` for the parent of a relative template. A fully specified destination goes directly to the receiving skill. Resolution prints a UTF-8 path without creating it. To check an absolute target against the configured live saves, run `python -B _shared/scripts/paths.py --check-target "$library"`. The check rejects the save folder, its ancestors and its contents. It cannot identify unconfigured save locations.

[Reference conventions](AGENTS.md#resolving-references) use `SKILL_ROOT` for a skill's own files and `SKILLS_ROOT` for the whole tree. `@skill:` and `@skills/` are resolved by [paths.py](_shared/scripts/paths.py), independently of the caller's working directory.

Edit [collection-layout.toml](_shared/layout/collection-layout.toml) for shared path changes. Add or remove the matching description row in the layout document when keys change. Run `python -B _shared/scripts/check_layout.py --sync` to refresh the path columns, then check the examples and run verification.

## Script entry points

Use Python 3.11+ for the offline builder and audits. Backup requires Windows, Python 3.12+ and RAR 5+. Browser tools use uv, Playwright and installed Chrome. Login storage requires Windows.

| Operation | Entry point | Instructions |
| --- | --- | --- |
| Search titles and read the Magnet links for matching IDs | [ggbases.py](archive/galgame-release-search/scripts/ggbases.py) | [Candidate search](archive/galgame-release-search/SKILL.md#検索ツール) |
| Resolve local scope, product boundaries and notes | [collection_rules.py](_shared/scripts/collection_rules.py) | [Private rules](_shared/layout/collection-overrides.md) |
| Check game folders and developer exclusions | [audit_game.py](audit/galgame-collection-audit/scripts/audit_game.py) | [Collection audit](audit/galgame-collection-audit/SKILL.md#実行) |
| Inspect local files and markers | [audit_collection.py](media/galgame-media-organizer/scripts/audit_collection.py) | [Read-only checks](media/references/audits.md) |
| Compare the index with HTML, files and site evidence | [audit_index.py](media/galgame-media-index/scripts/audit_index.py) | [Read-only checks](media/references/audits.md) |
| Back up a collection | [backup.py](backup/galgame-collection-backup/scripts/backup.py) | [Backup commands](backup/galgame-collection-backup/references/commands.md) |
| Generate an offline media index | [build_index.py](media/galgame-media-index/scripts/build_index.py) | [Media index layout](media/galgame-media-index/references/media-index-layout.md) · [Index data and regeneration](media/galgame-media-index/references/index-data.md) |
| Refresh the status of saved listings | [refresh_offers.py](media/galgame-media-index/scripts/refresh_offers.py) | [Listing refresh](media/galgame-media-index/references/offer-refresh.md) |
| Verify or refresh a site session | [site_login.py](login/site_login.py) | [Site-login reference](login/site-logins.md) |

The [login implementation reference](login/site-logins.md#実装の構成) maps the shared session code and site-specific checks.

[review.js](media/galgame-media-index/assets/review.js) evaluates coverage. [offer_links.py](media/galgame-media-index/scripts/offer_links.py) recognizes supported product links and [offer_check.py](media/galgame-media-index/scripts/offer_check.py) checks their listing status.

## Verification

Run from `skills/`. The checker also supports `python -B -m _shared.scripts.check_layout`. For the backup round trip, make `Rar.exe` available on PATH or set `$env:RAR_EXE` for this terminal.

```powershell
python -B _shared/scripts/check_layout.py
python -B -m unittest discover -s _shared/tests
python -B -m unittest discover -s audit/galgame-collection-audit/tests
python -B -m unittest discover -s media/galgame-media-organizer/tests
python -B -m unittest discover -s backup/galgame-collection-backup/tests
uv run --no-project --with playwright python -B -m unittest discover -s media/galgame-media-index/tests
uv run --no-project --with playwright python -B -m unittest discover -s archive/galgame-release-search/tests
uv run --no-project --with playwright python -B -m unittest discover -s login/tests
```

The index builder, local refresh service and offline audit share [site status calculations](media/galgame-media-index/scripts/site_review.py).

The file tests use temporary collections. [Collection file rules](_shared/scripts/collection_files.py) are shared by the inventory audit and backup. Browser tests use installed Chrome with local fixtures and an isolated profile. The tests cover search pagination, blocked pages, link validation, index controls, the local refresh service and session isolation with synthetic data. They do not use collection or account data.
