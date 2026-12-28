# Galgame collection skills

## Scope and routing

- Use the [skill index](README.md#choose-an-organizer) to select the organizer or standalone skill. Pass the requested works, releases, sites, and actions to each phase. Local-only tasks stay offline. Research alone does not include downloading the target files or changing the collection. Honor explicit exclusions and existing site-specific spending permissions.
- Update the [skill catalog and dependencies](README.md#skill-dependencies) when adding, moving, renaming, or removing a skill, or when its calls to other skills change.
- When replacing a field, command or workflow, update callers, tests and documentation together. Remove the superseded implementation and aliases. Migrate affected data once, preserving user edits.

## Investigation and reporting

Follow [site access](_shared/references/site-access.md) before online searches, including age confirmation, adult filters and sold-out listings. Track [progress and resumption](_shared/references/investigation-progress.md) across works and sites.

Use the [reporting rules](_shared/references/organization-report.md) for collection jobs and standalone research. Login checks, backup operations and tool maintenance use their own results. Keep private reports, share links, passwords and generated pages outside the repository. Only the login tools may store site sessions in their ignored local folders. Keep credentials and site sessions out of progress records. Never include product key values or serial card images in reports, indexes, logs or Git.

## Final checks

Use [collection audit](audit/galgame-collection-audit/SKILL.md) for standalone format reviews and after organizing files. Apply its local exclusions before inspecting the selected developer. Preserve the scope of partial requests. Search-only tasks do not trigger a collection audit.

## Resolving references

- `SKILL_ROOT` is the directory containing the active `SKILL.md`. Resolve its own scripts, assets and references there. Ordinary Markdown links are relative to the file containing them.
- `SKILLS_ROOT` is the ancestor containing `_shared/scripts/paths.py`. Resolve `@skills/` references from there. Resolve `@skill:` names by the target skill's front matter. An optional `#heading` identifies a section to read. These are project conventions, not shell substitutions. Use the [resolver](README.md#path-configuration) with the full alias when locating a file.
- Read only the referenced instructions required for the task. A reference does not expand the user's scope.

## Targets and working area

- Apply [filename conversion](_shared/layout/collection-layout.md#保存名の変換) only to names being assigned. Keep original labels for lookup, display and exclusions. Check for collisions before placement.

- Use the supplied destination first, then an existing folder for the verified release. Resolve remaining paths against the selected collection. Use the [regular layout](_shared/layout/collection-layout.md#通常整理) for regular organization and the [dedicated organizer](organizer/galgame-nukige-organizer/SKILL.md#作品と保存先) for `抜きゲー`.
- Use [the path definitions](_shared/layout/collection-layout.toml) for defaults. For each required root, the environment overrides `_shared/.local/paths.toml` ([example](_shared/layout/paths.example.toml)). Never infer a drive from the shell or a sample. If a required base is missing, defer the affected placement and report the missing key. Never write to a path with unresolved fields.
- Check supplied paths directly. For wider lookups, use the configured Everything endpoint for the target storage (local default `127.0.0.1:8081`). Limit queries to the requested works and drives. An unavailable or stale index does not establish that files are missing.
- Keep active gameplay saves and the [protected save paths](_shared/layout/collection-layout.md#ルートと作業領域) outside the operation. Check for overlap even with explicit destinations. Use `--check-target` on the actual write target when `save.live` is configured and check any other known live locations separately. Use the designated working area for research notes, logs, and temporary extractions. Resolve `workspace.archive` only when a working area is needed and none was supplied.

## Destination parameters

The organizer resolves the selected layout once. Map its paths to the receiving skill's declared inputs. Pass resolved paths, not layout keys or variable names. Pass a single target as `destination` or per-category targets as `destinations`. Multiple categories may share one directory. Keep the source materials and working area in the task context.

- **Explicit path or template.** Use the absolute path as supplied. If the skill accepts a template, resolve its base first and leave only the parts determined by the item for the receiving skill to fill in.
- **`deferred`.** Pass this value through and continue applicable research and reporting. Keep existing files at their current location or in the designated working area. Acquire items in advance only when requested.
- **Omitted.** For a delegated task, use a declared fallback in the supplied destinations, if any. Otherwise return the missing item to the organizer for resolution. Only the organizer or a standalone invocation may choose a default from the selected layout. Leave unused destinations unset.

Apply these rules to each item in `destinations`. An explicit path or `deferred` takes priority over any collection default for that item.

## Boxed sets

Preserve the complete set. Keep verified [boxed-set copies](organizer/galgame-regular-organizer/references/collection-box.md) and their developer-level counterparts even when their hashes match. Apply deduplication within each destination.

## Original release archives

- Keep archives that are themselves collection items, such as official patch packages or installer volumes, with the product.
- Retain outer distribution archives by default. After extraction, final placement, and verification, store them together under `workingArea.processedArchives` in the [collection path table](_shared/layout/collection-layout.md#ルートと作業領域). Follow the user's instructions for a different destination or deletion.
- Move all volumes of a split archive together and preserve any existing file with the same name. When moving across drives, verify the destination hashes before removing the source files. Leave unprocessed or unverified archives at their input location and skip the processed-archive folder on later intake passes.

## Distribution-group images

- When organizing incoming files, remove loose or extracted images whose filename stem equals `All For One And One For All`, ignoring case and image extension. Keep original archives intact. Audits, backups and research leave source files unchanged.
