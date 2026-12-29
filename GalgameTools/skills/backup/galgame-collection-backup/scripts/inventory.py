"""Map collection items to paths relative to the backup volume."""
from pathlib import Path
import stat
from collections import Counter
import os
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from _shared.scripts.paths import layout_paths
from _shared.scripts.collection_files import (
    AUDIO, DISC_FORMATS, IMAGES, PACKAGES, VIDEO,
    marker_kind, media_sections, needs_product_review, unrecognized_media_root,
)


def layout():
    entries = layout_paths()
    paths, sub = media_sections(entries)
    paths["printMaterials"] = Path(entries["printMaterials"])
    if any(len(v.parts) != 1 or v.anchor or v.name == '..' for v in paths.values()):
        raise ValueError('Check _shared/layout/collection-layout.toml')
    return paths, sub


MEDIA = AUDIO + DISC_FORMATS + VIDEO + "pdf epub cbz cbr psd".split() + PACKAGES
IGNORE = {'thumbs.db', 'desktop.ini', '.ds_store'}


def check(p):
    if p.is_symlink() or p.is_junction():
        raise ValueError(f'Link requires review: {p}')
    return p


def children(folder):
    return [check(p) for p in sorted(folder.iterdir()) if p.name.lower() not in IGNORE]


def is_marker(p):
    if not p.is_file():
        return False
    ext = p.suffix[1:].lower()
    if ext in MEDIA:
        return False
    if marker_kind(p, p.stat().st_size):
        return True
    raise ValueError(f'Confirm loose file: {p}')


def categories(developer, paths, sub, errors):
    result = []
    for d in children(developer):
        rel = d.relative_to(developer)
        if rel not in paths.values() and unrecognized_media_root(d):
            errors.append(f'Check media section: {d}')
            continue
        if rel not in paths.values():
            continue
        if not d.is_dir():
            errors.append(f'Expected a category directory: {d}')
            continue
        if rel == paths['audio.web']:
            for x in children(d):
                if x.is_dir() and x.relative_to(developer) in sub:
                    result.append((x, False))
                else:
                    errors.append(f'Check category: {x}')
        else:
            result.append((d, rel == paths['printMaterials']))
    for folder, print_material in result:
        if not print_material:
            for item in children(folder):
                if needs_product_review(item, item.is_dir()):
                    errors.append(f'Confirm product boundary: {item}')
    if not result and any(children(developer)):
        errors.append(f'No standard categories: {developer}')
    return result


def walk(folder):
    with os.scandir(folder) as entries:
        for entry in entries:
            path = folder / entry.name
            st = entry.stat(follow_symlinks=False)
            if getattr(st, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or entry.is_symlink():
                raise ValueError(f'Link requires review: {path}')
            if entry.is_dir():
                yield from walk(path)
            else:
                yield path, st


def members(item):
    if item.is_file():
        yield item
        return
    for path, _ in walk(item):
        yield path


def format_label(files, item, art):
    types = Counter()
    bk = False
    for p in files:
        ext = p.suffix[1:].lower()
        types[ext] += 1
        bk |= any(part.upper() == 'BK' for part in p.relative_to(item).parts[:-1])
    labels = [x for x in MEDIA if x in types]
    if art or not labels:
        labels.extend(x for x in IMAGES if x in types)
    if not labels:
        labels = [x for x in types if re.fullmatch('[a-z0-9]{1,8}', x) and x not in ('txt','ini','db','url')]
    if not labels:
        raise ValueError(f'Unknown item type: {item}')
    return '+'.join(x.upper() for x in labels) + ('+BK' if bk else '')


def inventory(roots, selected, only_markers=False):
    paths, sub = layout()
    groups = {}
    selected_keys = {name.casefold() for name in selected}
    missing = set(selected)
    rows, errors, empty = [], [], []
    for root in roots:
        for developer in root.iterdir():
            key = developer.name.casefold()
            if selected_keys and key not in selected_keys:
                continue
            if developer.is_dir():
                missing.discard(developer.name)
                groups.setdefault(key, []).append(developer)
    for developers in groups.values():
        name = developers[0].name
        if any(p.name != name for p in developers):
            errors.append(f"Developer name collision: {', '.join(map(str, developers))}")
            continue
        if selected and name not in selected:
            continue
        start = len(rows)
        issues = []
        seen = set()
        sources = {}
        try:
            for developer in developers:
                folders = categories(check(developer), paths, sub, issues)
                if issues:
                    break
                for d, art in folders:
                    for p in children(d):
                        rel = p.relative_to(developer.parent)
                        marker = is_marker(p)
                        if only_markers and not marker:
                            continue
                        try:
                            # Restore uses the original relative path regardless of the RAR format suffix.
                            key = rel.as_posix().casefold()
                            if key in sources:
                                raise ValueError(f"Restore path collision: {sources[key]} and {p}")
                            sources[key] = p
                            files = dict(walk(p)) if p.is_dir() else {p: p.stat()}
                            if not files:
                                raise ValueError(f'Empty folder: {p}')
                            dest = rel
                            if not marker:
                                label = format_label(files, p, art)
                                stem = p.stem if p.is_file() else p.name
                                dest = rel.with_name(f'{stem} ({label}).rar')
                            if len(dest.name.encode('utf-16-le')) > 510:
                                raise ValueError(f'Name too long: {dest}')
                            if str(dest).casefold() in seen:
                                raise ValueError(f'Destination collision: {dest}')
                            seen.add(str(dest).casefold())
                            rows.append((p, rel, dest, marker, files))
                        except (ValueError, OSError) as e:
                            issues.append(str(e))
        except (ValueError, OSError) as e:
            issues.append(str(e))
        if issues:
            del rows[start:]
            errors.extend(issues)
        elif len(rows) == start:
            empty.append(name)
    if missing:
        errors.append(f'Developer not found: {missing}')
    return rows, errors, empty
