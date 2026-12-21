"""Check shared layout tables, skill identifiers and local documentation references."""
import re
from urllib.parse import unquote

from paths import ROOTS, SHARED, SKILLS_ROOT, catalog, documents, layout_paths, resource, split_template


def sync_tables(write=False):
    source = SHARED / "collection-layout.md"
    entries = layout_paths()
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
        root, template = split_template(entries[key])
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
            raise ValueError("Layout is out of date. Run python -B _shared/paths.py --sync")
        newline = "\r\n" if b"\r\n" in source.read_bytes() else "\n"
        source.write_bytes(updated.replace("\n", newline).encode("utf8"))
    return len(entries)


def validate_link(source, link, skills):
    path, _, anchor = link.partition("#")
    if path.startswith("@"):
        target = resource(path, skills)
    else:
        if ".." in path.split("/"):
            raise ValueError("Use a skill name or skills-root reference")
        target = (source.parent / unquote(path)).resolve(strict=True) if path else source
        if not target.is_relative_to(SKILLS_ROOT):
            raise ValueError("Outside skills")
    if anchor:
        headings = re.findall(r"^#+ (.+)$", target.read_text("utf8"), re.M)
        ids = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
        if unquote(anchor).lower() not in ids:
            raise ValueError(f"Unknown heading in {target.name}")


def main():
    count = sync_tables()
    skills = catalog()
    readme = (SKILLS_ROOT / "README.md").read_text("utf8")
    keys = set(layout_paths()) | {f"roots.{name}" for name in ROOTS}
    prefixes = {key.split(".")[0] for key in keys if "." in key}
    errors = []
    for name, file in skills.items():
        if file.parent.name != name or f"]({file.relative_to(SKILLS_ROOT).as_posix()})" not in readme:
            errors.append(f"Check skill directory and README entry for {name}")
    links = 0
    for source in documents():
        text = source.read_text("utf8")
        for key in re.findall(r"`(\w+\.\w+(?:\.\w+)*)`", text):
            prefix = key.partition(".")[0]
            # The audio index owns its internal layout. Only its output root is shared.
            if prefix in prefixes and prefix != "audioIndex" and key not in keys:
                errors.append(f"{source.relative_to(SKILLS_ROOT)}: unknown path key {key}")
        references = re.findall(r"`(@(?:skills/|skill:)[^`\s]+)`", text)
        references += re.findall(r"\]\((?![a-z]+:)([^)\n]+)\)", text)
        for link in references:
            try:
                validate_link(source, link, skills)
                links += 1
            except (OSError, KeyError, ValueError) as error:
                errors.append(f"{source.relative_to(SKILLS_ROOT)}: {link}: {error}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Verified {count} paths, {len(skills)} skills and {links} local references.")


if __name__ == "__main__":
    main()
