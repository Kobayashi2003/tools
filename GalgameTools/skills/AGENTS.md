# Galgame collection skills

## Scope and routing

- Use the [skill index](README.md#choose-an-organizer) to select the organizer or standalone skill. Pass the requested works, releases, sites, and actions to each phase. Local-only tasks stay offline. Research alone does not include downloading the target files or changing the collection. Honor explicit exclusions and existing site-specific spending permissions.
- Update the [skill catalog and dependencies](README.md#skill-dependencies) when adding, moving, renaming, or removing a skill, or when its calls to other skills change.

## Investigation and reporting

Follow [site access](_shared/site-access.md) before online searches, including age confirmation, adult filters and sold-out listings. Track [progress and resumption](_shared/investigation-progress.md) across works and sites.

Use the [reporting rules](_shared/organization-report.md) for collection jobs and standalone research. Login checks, backup operations and tool maintenance use their own results. Keep private reports, share links, passwords and generated pages outside the repository. Only the login tools may store site sessions in their ignored local folders. Keep credentials and site sessions out of progress records.

## Targets and working area

- Use the supplied destination first, then an existing folder for the verified release. Resolve remaining paths against the selected collection. Use the [I-drive layout](_shared/collection-layout.md#iドライブの通常整理) for regular organization and the [dedicated organizer](organizer/galgame-nukige-organizer/SKILL.md#作品と保存先) for `抜きゲー`.
- Check supplied paths directly. For wider lookups, use the configured Everything endpoint for the target storage (local default `127.0.0.1:8081`). Limit queries to the requested works and drives. An unavailable or stale index does not establish that files are missing.
- Keep active gameplay saves and the [protected save paths](_shared/collection-layout.md#ルートと作業領域) outside the operation. Use the designated working area for research notes, logs, and temporary extractions. The default folder name is `workingArea.directoryName` in the same path table.

## Destination parameters

Use the receiving skill's declared inputs. Pass a single target as `destination` or per-category targets as `destinations`. Multiple categories may share one directory. Keep the source materials and working area in the task context.

- **Explicit path or template.** Use the absolute path as supplied. If the skill accepts a template, resolve its base first and leave only the parts determined by the item for the receiving skill to fill in.
- **`deferred`.** Pass this value through and continue applicable research and reporting. Keep existing files at their current location or in the designated working area. Acquire items in advance only when requested.
- **Omitted.** Resolve the path only if the current task calls for saving that item, using the selected collection's layout. A standalone skill may resolve the needed path directly.

Apply these rules to each item in `destinations`. An explicit path or `deferred` takes priority over any collection default for that item.

## Original release archives

- Keep archives that are themselves collection items, such as official patch packages or installer volumes, with the product.
- Retain outer distribution archives by default. After extraction, final placement, and verification, store them together under `workingArea.processedArchives` in the [collection path table](_shared/collection-layout.md#ルートと作業領域). Follow the user's instructions for a different destination or deletion.
- Move all volumes of a split archive together and preserve any existing file with the same name. When moving across drives, verify the destination hashes before removing the source files. Leave unprocessed or unverified archives at their input location and skip the processed-archive folder on later intake passes.

## Distribution-group images

- When organizing incoming files, remove loose or extracted images whose filename stem equals `All For One And One For All`, ignoring case and image extension. Keep original archives intact. Audits, backups and research leave source files unchanged.
