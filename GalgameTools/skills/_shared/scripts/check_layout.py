"""Check shared layout tables, skill identifiers and local documentation references."""
import argparse
import re
from urllib.parse import unquote

if __package__:
    from . import paths
else:
    import paths


def sync_tables(write=False):
    source = paths.LAYOUT / "collection-layout.md"
    entries = paths.layout_paths()
    original = source.read_text("utf8")
    lines = original.splitlines(keepends=True)
    seen = set()
    for index, line in enumerate(lines):
        cells = line.split("|")
        if len(cells) != 7 or not re.fullmatch(r" `[\w.]+` ", cells[2]):
            continue
        key = cells[2].strip(" `")
        if key in seen or key not in entries:
            raise ValueError(f"Duplicate or unknown row: {key}")
        seen.add(key)
        root, template = paths.split_template(entries[key])
        cells[3] = f" `{template}` "
        if root:
            cells[4] = f" `roots.{root}` "
        elif "`roots." in cells[4]:
            raise ValueError(f"Specify the relative base in the table: {key}")
        lines[index] = "|".join(cells)
    if entries.keys() - seen:
        raise ValueError(f"Missing rows: {sorted(entries.keys() - seen)}")
    updated = "".join(lines)
    if updated != original:
        if not write:
            raise ValueError("Layout is out of date. Run python -B _shared/scripts/check_layout.py --sync")
        newline = "\r\n" if b"\r\n" in source.read_bytes() else "\n"
        source.write_bytes(updated.replace("\n", newline).encode("utf8"))
    return entries


def validate_link(source, link, skills):
    path, _, anchor = link.partition("#")
    if path.startswith("@"):
        target = paths.resource(path, skills)
    else:
        path = unquote(path)
        if ".." in path.replace("\\", "/").split("/") or path.startswith(("/", "\\")):
            raise ValueError("Use a skill name or skills-root reference")
        target = (source.parent / path).resolve(strict=True) if path else source
        if not target.is_relative_to(paths.SKILLS_ROOT):
            raise ValueError("Outside skills")
    if anchor:
        headings = re.findall(r"^#+ (.+)$", target.read_text("utf8"), re.M)
        ids = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
        if unquote(anchor).lower() not in ids:
            raise ValueError(f"Unknown heading in {target.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sync", action="store_true", help="Update the collection layout tables before checking")
    args = parser.parse_args()
    try:
        entries = sync_tables(write=args.sync)
        skills = paths.catalog()
        if index := skills.get("galgame-media-index"):
            table = paths.table_paths(index.parent / "references" / "media-index-layout.md")
            if table.keys() & entries.keys() or any(not k.startswith("mediaIndex.") for k in table):
                raise ValueError("Index paths must use unique mediaIndex keys")
            entries.update(table)
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))
    readme = (paths.SKILLS_ROOT / "README.md").read_text("utf8")
    keys = set(entries) | {f"roots.{name}" for name in paths.ROOTS}
    prefixes = {key.split(".")[0] for key in keys if "." in key}
    errors = []
    for name, file in skills.items():
        if file.parent.name != name or f"]({file.relative_to(paths.SKILLS_ROOT).as_posix()})" not in readme:
            errors.append(f"Check skill directory and README entry for {name}")
    links = 0
    for source in paths.documents():
        text = source.read_text("utf8")
        for key in re.findall(r"`(\w+\.\w+(?:\.\w+)*)`", text):
            prefix = key.partition(".")[0]
            if prefix in prefixes and key not in keys:
                errors.append(f"{source.relative_to(paths.SKILLS_ROOT)}: unknown path key {key}")
        references = re.findall(r"`(@(?:skills/|skill:)[^`\s]+)`", text)
        references += re.findall(r"'(@(?:skills/|skill:)[^'\s]+)'", text)
        # Command examples are relative to skills/, even in nested documents.
        references += ["@skills/" + file for file in re.findall(r"(?:^|[` ])(_shared/[\w./-]+\.py)\b", text)]
        references += re.findall(r"\]\((?![a-z]+:)([^)\n]+)\)", text)
        for link in references:
            try:
                validate_link(source, link, skills)
                links += 1
            except (OSError, KeyError, ValueError) as error:
                errors.append(f"{source.relative_to(paths.SKILLS_ROOT)}: {link}: {error}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Verified {len(entries)} paths, {len(skills)} skills and {links} local references.")


if __name__ == "__main__":
    main()
