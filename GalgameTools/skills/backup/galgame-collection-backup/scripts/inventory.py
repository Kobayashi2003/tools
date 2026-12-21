"""Map collection items to paths relative to the backup volume."""
from pathlib import Path
import stat
from collections import Counter
import os
import re
import sys

SKILLS_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "_shared" / "scripts" / "paths.py").is_file())
sys.path.insert(0, str(SKILLS_ROOT))
from _shared.scripts.paths import layout_paths
from _shared.scripts.collection_files import IMAGES as IMAGE, PRODUCT, marker_kind


def layout():
    entries = layout_paths()
    paths = {k: Path(entries[k]) for k in ('audio.main', 'audio.other', 'mixedContent', 'printMaterials')}
    sub = {Path(v) for k, v in entries.items()
           if k.startswith('audio.') and Path(v).parent == paths['audio.other']}
    if not sub or any(len(v.parts) != 1 or v.anchor or v.name == '..' for v in paths.values()):
        raise ValueError('Check _shared/layout/collection-layout.toml')
    return paths, sub


MEDIA = 'wav flac tak tta ape alac wv mp3 wma m4a ogg opus aac dsf dff aiff iso bin img mdf mds ccd cue log nrg chd m2ts mts ts mp4 mkv webm avi wmv mpg mpeg mov vob flv pdf epub cbz cbr psd zip rar 7z'.split()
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


def categories(producer, paths, sub, errors):
    result = []
    for d in children(producer):
        rel = d.relative_to(producer)
        if rel not in paths.values() or not d.is_dir():
            continue
        if rel == paths['audio.other']:
            for x in children(d):
                if x.is_dir() and x.relative_to(producer) in sub:
                    result.append((x, False))
                else:
                    errors.append(f'Check category: {x}')
        else:
            result.append((d, rel == paths['printMaterials']))
        if rel == paths['audio.main']:
            for item in children(d):
                if item.is_dir() and not PRODUCT.match(item.name):
                    errors.append(f'Confirm product boundary: {item}')
    if not result and any(children(producer)):
        errors.append(f'No standard categories: {producer}')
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
        labels.extend(x for x in IMAGE if x in types)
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
        for producer in root.iterdir():
            key = producer.name.casefold()
            if selected_keys and key not in selected_keys:
                continue
            if producer.is_dir():
                missing.discard(producer.name)
                groups.setdefault(key, []).append(producer)
    for producers in groups.values():
        name = producers[0].name
        if any(p.name != name for p in producers):
            errors.append(f"Producer name collision: {', '.join(map(str, producers))}")
            continue
        if selected and name not in selected:
            continue
        start = len(rows)
        issues = []
        seen = set()
        sources = {}
        try:
            for producer in producers:
                folders = categories(check(producer), paths, sub, issues)
                if issues:
                    break
                for d, art in folders:
                    for p in children(d):
                        rel = p.relative_to(producer.parent)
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
        errors.append(f'Producer not found: {missing}')
    return rows, errors, empty
