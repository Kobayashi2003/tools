"""Map collection items to paths relative to the backup volume."""
from pathlib import Path
import stat
from collections import Counter
import os
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from backup_layout import destination, load_relations
from _shared.scripts.paths import layout_paths
from _shared.scripts.collection_rules import RuleBook, SKIP
from _shared.scripts.collection_files import (
    AUDIO, DISC_FORMATS, IMAGES, PACKAGES, VIDEO,
    marker_kind, media_sections, needs_product_review, suspect_group, unrecognized_media_root,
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


def is_marker(p):
    if not p.is_file():
        return False
    ext = p.suffix[1:].lower()
    if ext in MEDIA:
        return False
    if marker_kind(p, p.stat().st_size):
        return True
    raise ValueError(f'Confirm loose file: {p}')


def products(developer, paths, sub, rules):
    """Walk grouping levels only. A product, including its nested payload, stays intact."""
    def entries(folder):
        for item in sorted(folder.iterdir()):
            if item.name.lower() in IGNORE:
                continue
            role = rules.role(item.relative_to(developer))
            if role not in SKIP:
                yield check(item), role

    def units(folder, art):
        for item, role in entries(folder):
            directory = item.is_dir()
            if role != "default" and not directory:
                raise ValueError(f'Expected a directory: {item}')
            if role == "group":
                yield from units(item, art)
                continue
            review = role != "product" and not art
            if review and needs_product_review(item, directory):
                raise ValueError(f'Confirm product boundary: {item}')
            yield item, art, directory and review

    found = any(rules.role(p) in SKIP for p in paths.values())
    populated = False
    for category, _ in entries(developer):
        populated = True
        rel = category.relative_to(developer)
        if rel not in paths.values():
            if unrecognized_media_root(category):
                raise ValueError(f'Check media section: {category}')
            continue
        found = True
        if not category.is_dir():
            raise ValueError(f'Expected a category directory: {category}')
        if rel == paths['audio.web']:
            for branch, _ in entries(category):
                if not branch.is_dir() or branch.relative_to(developer) not in sub:
                    raise ValueError(f'Check category: {branch}')
                yield from units(branch, False)
        else:
            yield from units(category, rel == paths['printMaterials'])
    if not found and populated:
        raise ValueError(f'No standard categories: {developer}')


def contents(folder):
    with os.scandir(folder) as entries:
        for entry in entries:
            path = folder / entry.name
            st = entry.stat(follow_symlinks=False)
            if getattr(st, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or entry.is_symlink():
                raise ValueError(f'Link requires review: {path}')
            yield path, st


def product_contents(folder):
    entries = list(contents(folder))
    if suspect_group((p, stat.S_ISDIR(st.st_mode), st.st_size) for p, st in entries):
        raise ValueError(f'Confirm product boundary: {folder}')
    return entries


def walk(folder, *, review=False):
    entries = product_contents(folder) if review else contents(folder)
    for path, info in entries:
        if stat.S_ISDIR(info.st_mode):
            yield from walk(path)
        else:
            yield path, info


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


def inventory(roots, selected, only_markers=False, *, local=None, indexes=()):
    book = RuleBook(local)
    relations = load_relations(indexes)
    skipped = {}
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
            rules = book.for_developer(name)
            if rules.excluded:
                skipped[Path(name)] = "excluded"
                continue
            skipped.update({Path(name) / path: role for path, role in rules.roles.items() if role in SKIP})
            for developer in developers:
                for p, art, review in products(check(developer), paths, sub, rules):
                    rel = p.relative_to(developer.parent)
                    marker = is_marker(p)
                    if only_markers and not marker:
                        if review:
                            product_contents(p)
                        continue
                    try:
                        # Restore uses the original relative path regardless of the RAR format suffix.
                        key = rel.as_posix().casefold()
                        if key in sources:
                            raise ValueError(f"Restore path collision: {sources[key]} and {p}")
                        sources[key] = p
                        files = dict(walk(p, review=review)) if p.is_dir() else {p: p.stat()}
                        if not files:
                            raise ValueError(f'Empty folder: {p}')
                        archive_name = None
                        if not marker:
                            label = format_label(files, p, art)
                            stem = p.stem if p.is_file() else p.name
                            archive_name = f'{stem} ({label}).rar'
                        dest = destination(rel, paths, relations, archive_name)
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
    return rows, errors, empty, skipped
