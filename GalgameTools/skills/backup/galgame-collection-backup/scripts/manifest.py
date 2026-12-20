"""Atomic per-producer catalog and version selection."""
import json
import os
from pathlib import Path
import tempfile
from inventory import check


def safe(root, name):
    part = Path(name)
    if part.anchor or '..' in part.parts or ':' in name or not part.parts:
        raise ValueError(name)
    p = root
    for segment in part.parts:
        p = check(p / segment)
    return p


def write_json(file, obj):
    with tempfile.NamedTemporaryFile('w', dir=file.parent, encoding='utf8', delete=False) as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, file)


def activate(data, name, record):
    for previous in data.values():
        if previous['source'].casefold() == record['source'].casefold():
            previous['historical'] = True
    data[name] = record


def current(data):
    active = {}
    for name, rec in data.items():
        if rec.get('historical'):
            continue
        key = rec['source'].casefold()
        if key in active:
            raise ValueError(f'Ambiguous versions: {key}')
        active[key] = (name, rec)
    return list(active.values())
