"""Read-only inventory of explicitly selected developers and audio trees."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
import re
from pathlib import Path
import stat
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from _shared.scripts.paths import layout_paths
from _shared.scripts.collection_files import IMAGES, PREFIX, PRODUCT, marker_kind

AUDIO = set("wav flac mp3 ape tak m4a wma ogg opus aac alac aiff wv tta dsf dff".split())
CONTAINERS = set("zip rar 7z iso mdf img bin nrg chd mp4 mkv webm avi wmv".split())
IGNORE = {"thumbs.db", "desktop.ini", ".ds_store"}


def identity(name):
    # Preserve edition, date, punctuation and catalog number.
    return unicodedata.normalize("NFC", PREFIX.sub("", name)).casefold()


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inventory(developers=(), audio=(), games=(), *, box_albums=()):
    if box_albums and (developers or audio or games):
        raise ValueError("Audit BOX albums separately from developer or index inventories")
    result = {"games": [], "media": [], "markers": [], "issues": []}
    if box_albums:
        result["scope"] = "box-album"
    images = defaultdict(list)
    matches = defaultdict(list)
    visited = {}

    def issue(code, *paths):
        result["issues"].append({"code": code, "paths": list(map(str, paths))})

    def children(folder):
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    if entry.name.lower() in IGNORE:
                        continue
                    path = folder / entry.name
                    try:
                        st = entry.stat(follow_symlinks=False)
                    except OSError:
                        issue("unreadable", path)
                        continue
                    if entry.is_symlink() or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                        issue("link-skipped", path)
                        continue
                    yield path, stat.S_ISDIR(st.st_mode), st.st_size
        except OSError:
            issue("unreadable", folder)

    def scan(folder, *, album_root=False):
        if folder in visited:
            return visited[folder]
        visited[folder] = False
        contents = list(children(folder))
        if not contents:
            issue("empty-or-inaccessible", folder)
            return False
        if folder.name.upper() == "BK" and len(contents) == 1:
            file, directory, _ = contents[0]
            if not directory and file.stem.lower() in {"disc", "cover", "back", "front"} and file.suffix[1:].lower() in IMAGES:
                issue("single-image-in-bk", file)
        media = [(p, size) for p, directory, size in contents
                 if not directory and p.suffix[1:].lower() in AUDIO | CONTAINERS]
        # A multi-disc product may hold all its audio in CD1, CD2, etc.
        has_media = bool(media)
        for child, directory, _ in contents:
            if album_root and re.match(r"^\[[0-9X]{6}\]", PREFIX.sub("", child.name), re.I):
                issue("check-box-date", child)
            if directory:
                child_media = scan(child)
                if album_root and not child_media:
                    issue("check-box-product", child)
                has_media |= child_media
        visited[folder] = has_media
        if has_media:
            matches[folder.parent, identity(folder.name)].append(("media", folder))
        if media:
            result["media"].append({"path": str(folder), "files": len(media),
                                    "audioFiles": sum(p.suffix[1:].lower() in AUDIO for p, _ in media)})
            for p, size in media:
                if not size:
                    issue("empty-media", p)
                if PRODUCT.match(p.name):
                    matches[folder, identity(p.stem)].append(("media", p))
        if folder.name.upper() == "BK" or (box_albums and not album_root):
            return has_media
        for p, directory, size in contents:
            if directory:
                continue
            # An album's own dated jacket is not a second product. A named
            # subcategory (e.g. a series) can still contain standalone markers.
            if not album_root and has_media and PRODUCT.match(folder.name) and p.suffix[1:].lower() in IMAGES:
                if media or identity(folder.name) == identity(p.stem):
                    continue
            if album_root and identity(p.stem) in {"cover", "disc", "back", "front"}:
                issue("check-loose-file", p)
                continue
            kind = marker_kind(p, size, short_name=album_root)
            if not kind:
                if album_root or (PRODUCT.match(p.name) and p.suffix[1:].lower() not in AUDIO | CONTAINERS):
                    issue("check-loose-file", p)
                continue
            name = p.name if kind == "extensionless" else p.stem
            result["markers"].append({"path": str(p), "kind": kind})
            matches[folder, identity(name)].append(("marker", p))
            if kind == "extensionless" or p.name.startswith("-"):
                issue("nonstandard-marker", p)
            if kind == "image":
                try:
                    images[folder if album_root else None, digest(p)].append(p)
                except OSError:
                    issue("unreadable", p)

        return has_media

    def game_list(folder):
        games_here = list(children(folder))
        if not games_here:
            issue("empty-or-inaccessible", folder)
        for p, directory, _ in games_here:
            if directory:
                result["games"].append(str(p))
            else:
                issue("check-game-file", p)

    def category_dirs(developer, categories):
        # Walk only declared branches. Never descend into the game files.
        def visit(parent, paths):
            for child, directory, _ in children(parent):
                if not directory:
                    continue
                relative = child.relative_to(developer)
                if relative in paths:
                    yield child, paths[relative]
                else:
                    nested = {p: k for p, k in paths.items() if relative in p.parents}
                    if nested:
                        yield from visit(child, nested)

        yield from visit(developer, categories)

    if developers:
        layout = layout_paths()
        pc = Path(layout["pcGamePathTemplate"]).parent.relative_to(layout["developerPath"])
        categories = {Path(layout[key]): "audio" for key in ("audio.main", "audio.other", "mixedContent")}
        if pc in categories or any(not p.parts or p.anchor or ".." in p.parts for p in (pc, *categories)):
            raise ValueError("Invalid collection layout. Use explicit --games and --audio roots.")
        categories[pc] = "games"
        if any(parent in categories for p in categories for parent in p.parents):
            raise ValueError("Overlapping categories. Use explicit --games and --audio roots.")
        for developer in developers:
            found = set()
            for path, kind in category_dirs(developer, categories):
                found.add(kind)
                if kind == "games":
                    game_list(path)
                else:
                    scan(path)
            if not found:
                issue("nonstandard-developer", developer)
            elif "games" not in found:
                issue("missing-game-directory", developer)
    for path in games:
        game_list(path)
    for path in audio:
        scan(path)
    for path in box_albums:
        scan(path, album_root=True)
    for group in matches.values():
        if sum(kind == "marker" for kind, _ in group) > 1:
            issue("duplicate-marker", *(p for _, p in group))
        if len({kind for kind, _ in group}) > 1:
            issue("marker-and-media", *(p for _, p in group))
    for paths in images.values():
        if len(paths) > 1:
            issue("same-image", *paths)
    result["games"] = sorted(set(result["games"]))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("developer", "audio", "games"):
        parser.add_argument("--" + arg, type=Path, action="append", default=[])
    parser.add_argument("--box-album", type=Path, action="append", default=[],
                        help="Inspect the ALBUM root of a confirmed BOX separately")
    args = parser.parse_args()
    if not any(vars(args).values()):
        parser.error("Specify --developer, --audio, --games or --box-album")
    for roots in vars(args).values():
        for i, root in enumerate(roots):
            if not root.is_dir() or root.is_symlink() or getattr(root.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                parser.error(f"Expected a directory, not a link: {root}")
            roots[i] = root.absolute()
    try:
        result = inventory(args.developer, args.audio, args.games, box_albums=args.box_album)
    except (KeyError, IndexError, OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result["issues"]))


if __name__ == "__main__":
    sys.exit(main())
