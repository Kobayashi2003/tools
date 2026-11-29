# Galgame skills

Each skill's `SKILL.md` describes when to use it and links to its instructions and supporting files.

| Skill | What it does |
| --- | --- |
| [galgame-company-prep](galgame-company-prep/SKILL.md) | Coordinates publisher-wide audio organization, source research, official extras, patches, and full-unlock saves. |
| [galgame-audio-organizer](galgame-audio-organizer/SKILL.md) | Catalogs releases, organizes local audio and disc images, and creates placeholders for missing audio. |
| [galgame-audio-source-review](galgame-audio-source-review/SKILL.md) | Verifies audio sources, listings, and artwork, then updates the HTML audio index. |
| [galgame-official-archive](galgame-official-archive/SKILL.md) | Collects official extras and patches, using 2DFan when an official patch is unavailable. |
| [galgame-save-archive](galgame-save-archive/SKILL.md) | Finds and archives compatible saves that unlock all CGs and replays. |
| [login-kf](login-kf/SKILL.md) | Verifies and refreshes login cookies for the 绯月 forum. |
| [login-pikpak](login-pikpak/SKILL.md) | Saves PikPak cookies and checks whether they restore the Web Drive file list. |
| [login-2dfan](login-2dfan/SKILL.md) | Verifies and refreshes 2DFan login cookies for patch and save downloads. |

Shared instructions cover [collection layout](_shared/collection-layout.md), [audio release identification](_shared/audio-products.md), [artwork and placeholders](_shared/audio-artwork.md), and [site login](_shared/site-logins.md).

## Skill dependencies

Arrows point from the calling skill to the skill it uses. Dashed arrows show conditional calls.

```mermaid
flowchart TD
    Company["galgame-company-prep"] --> Organizer["galgame-audio-organizer"]
    Company --> Review["galgame-audio-source-review"]
    Company --> Official["galgame-official-archive"]
    Company --> Saves["galgame-save-archive"]

    Review -. When acquired audio needs organizing .-> Organizer
    Official -. When bundled audio needs organizing .-> Organizer
    Review -. When checking the KF forum .-> KF["login-kf"]
    Review -. When checking PikPak Web Drive .-> PikPak["login-pikpak"]
    Official -. When a 2DFan patch requires login .-> TwoDFan["login-2dfan"]
    Saves -. When a 2DFan save requires login .-> TwoDFan
```
