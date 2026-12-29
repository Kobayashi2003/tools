"""Resolve private developer instructions and deterministic collection boundaries."""
import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path, PureWindowsPath
import stat
import tomllib
import unicodedata

if __package__:
    from .collection_files import media_sections
    from .paths import SHARED, filename, layout_paths, relative
else:
    from collection_files import media_sections
    from paths import SHARED, filename, layout_paths, relative

LOCAL = SHARED / ".local"
SKIP = {"excluded", "preserved"}


def developer_key(name):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Expected a nonempty developer name")
    return unicodedata.normalize("NFC", filename(name.strip())).casefold()


def subpath(value):
    if not isinstance(value, str):
        raise ValueError("Expected a developer-relative path")
    return Path(*PureWindowsPath(relative(value)).parts)


def check_local_directory(folder):
    try:
        info = folder.lstat()
    except FileNotFoundError:
        return
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"Expected a local directory: {folder}")


def read_local(path):
    mode = path.lstat()
    if not stat.S_ISREG(mode.st_mode) or getattr(mode, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"Expected a local file: {path}")
    return path.read_text("utf-8-sig")


def front_matter(text):
    """A leading +++ block is the only machine-readable part of a local rule."""
    lines = text.lstrip().splitlines()
    if not lines or lines[0].strip() != "+++":
        return {}, text.strip()
    for i in range(1, len(lines)):
        if lines[i].strip() == "+++":
            return tomllib.loads("\n".join(lines[1:i])), "\n".join(lines[i+1:]).strip()
    raise ValueError("Unclosed +++ front matter")


def declarations(config, layout):
    """Recognize only explicit levels. A descendant cannot turn an album into a group."""
    roles = {}
    if config.keys() - {"preserve", "exclude", "media", "games"}:
        raise ValueError("Unknown collection rule")
    media = config.get("media", {})
    games = config.get("games", {})
    if not isinstance(media, dict) or media.keys() - {"groups", "products"}:
        raise ValueError("Expected [media] groups or products")
    if not isinstance(games, dict) or games.keys() - {"groups"}:
        raise ValueError("Expected [games] groups")
    sections, web = media_sections(layout)
    media_parents = {sections["audio.main"], sections["otherMedia"], Path(layout["printMaterials"]), *web}
    console = Path(layout["consoleGameDirectory"])
    pc = Path(layout["pcGamePathTemplate"]).parent.relative_to(layout["developerPath"])

    def add(data, key, role, parents):
        values = data.get(key, [])
        if not isinstance(values, list):
            raise ValueError(f"Expected an array of paths for {key}")
        for item in sorted(map(subpath, values), key=lambda p: len(p.parts)):
            if item in roles:
                raise ValueError(f"Duplicate or conflicting role: {item}")
            if item.parent not in parents:
                raise ValueError(f"Invalid or undeclared parent: {item}")
            roles[item] = role
            if role == "group":
                parents.add(item)

    add(media, "groups", "group", media_parents)
    add(media, "products", "product", media_parents)
    game_parents = {console}
    add(games, "groups", "group", game_parents)
    parents = {Path(), pc, sections["audio.web"], *media_parents, *game_parents}
    add(config, "preserve", "preserved", parents)
    add(config, "exclude", "excluded", parents)
    for item in roles:
        if any(roles.get(parent) in SKIP for parent in item.parents):
            raise ValueError(f"Declaration inside a skipped directory: {item}")
    return roles


@dataclass
class Rules:
    excluded: bool = False
    roles: dict = field(default_factory=dict)
    instructions: str = ""
    source: Path | None = None

    def role(self, path):
        if self.excluded:
            return "excluded"
        for parent in path.parents:
            if self.roles.get(parent) in SKIP:
                return self.roles[parent]
        return self.roles.get(path, "default")

    def role_in_collection(self, developer, path):
        """Match a developer segment followed by a declared branch, without touching disk."""
        if self.excluded:
            return "excluded"
        if not self.roles:
            return "default"
        key = developer_key(developer)
        for parent in reversed(path.parents):
            if parent.name and unicodedata.normalize("NFC", parent.name).casefold() == key:
                role = self.role(path.relative_to(parent))
                if role != "default":
                    return role
        return "default"


class RuleBook:
    """One snapshot of developer names per operation. Read only requested profiles."""

    def __init__(self, local=None):
        local = LOCAL if local is None else local
        check_local_directory(local)
        source = local / "exclusions.toml"
        try:
            config = tomllib.loads(read_local(source))
        except FileNotFoundError:
            config = {"developers": []}
        if config.keys() != {"developers"} or not isinstance(config["developers"], list):
            raise ValueError(f"Expected a developers array in {source}")
        self.excluded = {developer_key(name) for name in config["developers"]}
        if len(self.excluded) != len(config["developers"]):
            raise ValueError(f"Duplicate developer in {source}")
        self.files = {}
        folder = local / "overrides"
        check_local_directory(folder)
        try:
            entries = list(folder.iterdir())
        except FileNotFoundError:
            entries = []
        for entry in entries:
            if entry.suffix.lower() == ".md":
                key = developer_key(entry.stem)
                if key in self.files:
                    raise ValueError(f"Conflicting developer profiles: {entry}")
                self.files[key] = entry

    def for_developer(self, name, layout=None):
        key = developer_key(name)
        if key in self.excluded:
            return Rules(excluded=True)
        path = self.files.get(key)
        if path is None:
            return Rules()
        try:
            config, instructions = front_matter(read_local(path))
            roles = declarations(config, layout or layout_paths()) if config else {}
        except (OSError, ValueError, KeyError) as error:
            raise ValueError(f"Check {path}: {error}") from error
        return Rules(roles=roles, instructions=instructions, source=path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--developer", required=True, help="Original developer name")
    parser.add_argument("--path", help="Optional path relative to the developer directory")
    args = parser.parse_args()
    try:
        rules = RuleBook().for_developer(args.developer)
        path = subpath(args.path) if args.path else Path()
    except (ValueError, KeyError, OSError) as error:
        parser.error(str(error))
    print(json.dumps({"developer": args.developer, "role": rules.role(path),
                      "profile": str(rules.source) if rules.source else None,
                      "directories": {p.as_posix(): role for p, role in rules.roles.items()},
                      "instructions": rules.instructions}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
