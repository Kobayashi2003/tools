# Galgame tools

## Layout

Give each patch project its own directory under `patches/`. When adding,
moving, or renaming a project, update the [patch index](patches/README.md).

## Skills

The entire `skills/` tree is exempt from [Code/AGENTS.md](../../AGENTS.md).
When working there, follow the relevant `SKILL.md` and its linked references.
When adding, renaming, or removing a skill, update the [skill index](skills/README.md).

## Small local tools

For narrowly scoped local tools, the following rules override the
language-specific scaffolding and development checks in
[Code/AGENTS.md](../../AGENTS.md).

- Use a single script or a minimal project when it meets the tool's needs. Run
  it directly with its runtime or build tool when possible. Keep manifests,
  lockfiles, runtime pins, and launchers when needed to build or run the tool
  or reproduce its patches.
- Linters, formatters, static type checkers, and test frameworks are optional.
  Verify changes with an existing test, a build, or a sample run as appropriate.
- Document prerequisites, how to run the tool, and supported builds in the
  project README.

## Patch handling

- Check that the patch matches the target game build before installing it.
  Make a restorable backup of each file before replacing it.
- Record the games and builds processed and how they were verified in the
  project README.
