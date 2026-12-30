"""Atomic per-developer catalog and version selection."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
from uuid import uuid4
from inventory import check
from _shared.scripts.paths import relative


def safe(root, name):
    part = Path(relative(name))
    p = root
    for segment in part.parts:
        p = check(p / segment)
    return p


def history_name(name):
    path = Path(name)
    return (Path('.backup/history') / path.parts[0] / uuid4().hex / path.name).as_posix()


def publish(file, data, name, record, stage, out, *, retire=None):
    """Keep the previous payload until its replacement and catalog are both installed."""
    pending = check(file.with_suffix('.pending'))
    previous = check(file.with_suffix('.previous'))
    if previous.exists():
        raise ValueError(f'Unfinished backup: {previous}')
    updated = data.copy()
    if retire:
        root = file.parents[2]
        source = safe(root, retire)
        key = history_name(retire)
        history = safe(root, key)
        updated[key] = dict(updated.pop(retire), historical=True)
    updated[name] = record
    # Exclusive creation keeps an interrupted run visible for manual review.
    with ExitStack() as rollback:
        stream = pending.open('x', encoding='utf8')
        rollback.callback(pending.unlink, missing_ok=True)
        with stream:
            json.dump(updated, stream, ensure_ascii=False, indent=1)
            stream.flush()
            os.fsync(stream.fileno())
        if retire:
            history.parent.mkdir(parents=True)
            rollback.callback(history.parent.rmdir)
            source.rename(history)
            rollback.callback(history.rename, source)
        replacing = name in data and out.exists()
        if replacing:
            out.rename(previous)
            rollback.callback(previous.rename, out)
        # On Windows rename fails if an unexpected destination has appeared.
        stage.rename(out)
        rollback.callback(out.rename, stage)
        pending.replace(file)
        rollback.pop_all()
    if replacing:
        previous.unlink()
    return updated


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
