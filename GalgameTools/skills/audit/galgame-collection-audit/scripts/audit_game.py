"""Read-only format checks for explicitly selected PC game folders."""
import argparse
from collections import defaultdict
from datetime import date
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import sys
import tomllib
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from _shared.scripts.collection_files import IMAGES
from _shared.scripts.paths import FIELD, absolute, filename_text, layout_paths

EXCLUSIONS = Path(__file__).resolve().parents[1] / ".local" / "exclusions.toml"
MATERIALS = ("マニュアル", "レーベル", "ジャケット")
DISC_SIDECARS = {".mds", ".ccd", ".sub", ".cue"}
DISC_EXTENSIONS = DISC_SIDECARS | {".iso", ".mdf", ".img", ".bin", ".nrg", ".cdi", ".cif", ".d88", ".fdi", ".chd", ".cso"}
INSTALL_EXTENSIONS = {".exe", ".msi", ".bin", ".cab", ".dat", ".xp3", ".arc", ".pak", ".pck", ".rpa"}
FIELDS = {
    "releaseDateYYMMDD": r"(?P<date>[0-9]{6})",
    "title": r"(?P<title>\S(?:.*\S)?)",
    "number": r"(?P<number>[1-9][0-9]*)",
    "methodSuffix": r"(?: \(AI\)| \(Hand Drawn\))?",
}


def identity(name):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Expected a nonempty developer name")
    return unicodedata.normalize("NFC", name.strip()).casefold()


def exclusions(path):
    try:
        config = tomllib.loads(path.read_text("utf-8-sig"))
    except FileNotFoundError:
        return set()
    if config.keys() != {"developers"} or not isinstance(config["developers"], list):
        raise ValueError(f"Expected a developers array in {path}")
    return {identity(name) for name in config["developers"]}


def pattern(template, **literal):
    """Escape layout text and supplied names. Only known fields are variable."""
    pieces = FIELD.split(template)
    for i, part in enumerate(pieces):
        if i % 2 == 0:
            pieces[i] = re.escape(part)
        else:
            pieces[i] = re.escape(literal[part]) if part in literal else FIELDS[part]
    return re.compile("".join(pieces))


def name_issue(folder, developer, template):
    # Check only the suffix owned by this layout, including the regular developer level.
    developer = filename_text(developer)
    tail = "/".join(folder.parts[-len(Path(template).parts):])
    match = pattern(Path(template).as_posix(), developer=developer).fullmatch(tail)
    if not match:
        return "game-path", template.replace("{developer}", developer)
    value = match["date"]
    try:
        date(2000 + int(value[:2]), int(value[2:4]), int(value[4:]))
    except ValueError:
        return "release-date", value
    label = re.search(r"\s(初回限定版|初回版|特別版|パッケージ版|ダウンロード版|DL版|Disc版)$", match["title"], re.I)
    if label:
        return "check-edition-label", label[1]
    return None


def entry_info(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OSError(f"Link or reparse point skipped: {path}")
    if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        raise OSError(f"Unsupported file type: {path}")
    return info


def directory(path):
    return stat.S_ISDIR(entry_info(path).st_mode)


def missing_companions(files):
    """One finding per missing member, including when IMG and SUB share a CCD."""
    groups = defaultdict(set)
    for path in files:
        groups[PureWindowsPath(path.with_suffix(""))].add(path.suffix.lower())
    for stem, extensions in groups.items():
        if ".mds" in extensions and not extensions.intersection({".mdf", ".iso"}):
            yield stem, ".mdf / .iso"
        if ".mdf" in extensions and ".mds" not in extensions:
            yield stem, ".mds"
        if ".ccd" in extensions and ".img" not in extensions:
            yield stem, ".img"
        if extensions.intersection({".img", ".sub"}) and ".ccd" not in extensions:
            yield stem, ".ccd"


class GameAudit:
    """Collect findings for one game without opening the game payload or following links."""

    def __init__(self, layout):
        self.layout = layout
        self.issues = []
        self.blocked = []
        self.media = "blocked"

    def issue(self, code, path, detail=""):
        self.issues.append({"code": code, "path": str(path), "detail": detail})

    def children(self, folder):
        try:
            items = sorted(folder.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            self.blocked.append(str(exc))
            return
        if not items:
            self.issue("empty-directory", folder)
        for path in items:
            try:
                info = entry_info(path)
                is_dir = stat.S_ISDIR(info.st_mode)
            except OSError as exc:
                self.blocked.append(str(exc))
                continue
            suffix = path.suffix.lower()
            if not is_dir and (suffix in {".part", ".crdownload", ".tmp"}
                               or (suffix[1:] in IMAGES and path.stem.casefold() == "all for one and one for all")):
                self.issue("check-leftover", path)
                continue
            yield path, is_dir, info.st_size

    def disc(self, folder):
        files = []
        found = False
        for path, is_dir, size in self.children(folder):
            if not is_dir:
                suffix = path.suffix.lower()
                if suffix not in DISC_EXTENSIONS:
                    continue
                if not size:
                    self.issue("empty-disc-file", path)
                    continue
                files.append(path)
                if suffix not in DISC_SIDECARS:
                    found = True
                continue
            materials = [name for name in MATERIALS if name in path.name]
            if materials:
                self.check_nonempty(path)
                expected = "・".join(materials)
                if path.name != expected:
                    self.issue("disc-material-name", path, expected)
            else:
                found = self.disc(path) or found
        for stem, missing in missing_companions(files):
            self.issue("check-disc-companion", stem, missing)
        return found

    def game_files(self, folder):
        # Stop at the first payload candidate. Completeness is checked against the archive record.
        for path, is_dir, size in self.children(folder):
            if is_dir:
                if self.game_files(path):
                    return True
            elif size and path.suffix.lower() in INSTALL_EXTENSIONS:
                return True
        return False

    def packages(self, folder, key):
        single = pattern(Path(self.layout[key]).name)
        numbered = pattern(Path(self.layout[key + "Numbered"]).name)
        numbers = set()
        for path, is_dir, _ in self.children(folder):
            if not is_dir:
                self.issue("loose-patch", path)
                continue
            match = numbered.fullmatch(path.name)
            if not match and not single.fullmatch(path.name):
                self.issue("patch-name", path)
                continue
            number = match["number"] if match else None
            if number in numbers:
                self.issue("duplicate-patch-number", path)
            numbers.add(number)
            self.check_nonempty(path)
        if None in numbers and len(numbers) > 1:
            self.issue("mixed-patch-numbering", folder)

    def check_nonempty(self, path):
        try:
            with os.scandir(path) as entries:
                if next(entries, None) is None:
                    self.issue("empty-directory", path)
        except OSError as exc:
            self.blocked.append(str(exc))

    def save_or_bonus(self, folder, save):
        for path, is_dir, _ in self.children(folder):
            if not is_dir:
                self.issue("missing-subfolder", path)
            elif save:
                for entry, subdir, _ in self.children(path):
                    if subdir and entry.name.casefold() == path.name.casefold():
                        self.issue("check-save-wrapper", entry)
            else:
                self.check_nonempty(path)

    def inspect_media(self, root):
        """Separate media evidence from unrelated folder findings."""
        layout = self.layout
        markers = {layout["game.unfound"]: "unfound", layout["game.notRequired"]: "not_required"}
        media = {layout["gameDisc.directory"]: self.disc, layout["gameFiles.directory"]: self.game_files}
        entries = list(self.children(root))
        other = []
        marked = []
        present = False
        start = len(self.issues)
        for path, is_dir, size in entries:
            if path.name in markers:
                marked.append(markers[path.name])
                if is_dir or size:
                    self.issue("invalid-game-marker", path)
            elif path.name in media:
                if not is_dir:
                    self.issue("expected-media-directory", path)
                    continue
                before = len(self.issues)
                if media[path.name](path):
                    present = True
                elif not self.blocked and len(self.issues) == before:
                    self.issue("no-game-data", path)
            else:
                other.append((path, is_dir))

        if len(marked) > 1:
            self.issue("conflicting-game-markers", root)
        if present and marked:
            self.issue("game-marker-with-media", root)
        if self.blocked:
            return other
        if marked == ["not_required"] and not present and not other and len(self.issues) == start:
            self.issue("check-missing-extras", root)
        if len(self.issues) != start:
            self.media = "review"
        elif present:
            self.media = "present"
        elif marked:
            self.media = marked[0]
        else:
            self.media = "review"
            self.issue("missing-game-marker", root)
        return other

    def inspect(self, root, developer, nukige):
        layout = self.layout
        template = layout["nukige.game" if nukige else "pcGamePathTemplate"]
        finding = name_issue(root, developer, template)
        if finding:
            self.issue(finding[0], root, finding[1])
        packages = {str(Path(layout[key]).parent): key for key in ("patch.crack", "patch.uncensored")}
        save = str(Path(layout["fullSavePathTemplate"]).parent)
        opaque = {layout["nukige.audio"], layout["nukige.mixed"]} if nukige else set()
        for path, is_dir in self.inspect_media(root):
            if not is_dir:
                self.issue("check-loose-file", path)
            elif path.name in packages:
                self.packages(path, packages[path.name])
            elif path.name in (save, layout["bonus.root"]):
                self.save_or_bonus(path, path.name == save)
            elif path.name == layout["patch.update"]:
                for child, nested, _ in self.children(path):
                    if nested:
                        self.check_nonempty(child)
            elif path.name in opaque:
                self.check_nonempty(path)
            else:
                self.issue("check-placement", path)


def audit_game(root, developer, nukige, layout):
    audit = GameAudit(layout)
    try:
        for part in (*reversed(root.parents), root):
            if not directory(part):
                raise NotADirectoryError(str(part))
        audit.inspect(root, developer, nukige)
    except OSError as exc:
        audit.blocked.append(str(exc))
    return {"game": str(root), "media": audit.media, "issues": audit.issues, "blocked": audit.blocked}


def run(developer, games, nukige, config):
    if identity(developer) in exclusions(config):
        return {"developer": developer, "status": "excluded", "games": []}
    roots = dict.fromkeys(map(absolute, games))
    if not roots:
        return {"developer": developer, "status": "eligible", "games": []}
    layout = layout_paths()
    reports = [audit_game(root, developer, nukige, layout) for root in roots]
    if any(r["blocked"] for r in reports):
        status = "blocked"
    elif any(r["issues"] for r in reports):
        status = "review"
    else:
        status = "checked"
    return {"developer": developer, "status": status, "games": reports}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--developer", required=True, help="Verified original developer name")
    parser.add_argument("--nukige", action="store_true", help="Use the flat game layout")
    parser.add_argument("games", type=Path, nargs="*", help="Absolute game directories. Omit to check eligibility only.")
    args = parser.parse_args()
    try:
        result = run(args.developer, args.games, args.nukige, EXCLUSIONS)
    except (KeyError, OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result["status"] in {"blocked", "review"})


if __name__ == "__main__":
    sys.exit(main())
