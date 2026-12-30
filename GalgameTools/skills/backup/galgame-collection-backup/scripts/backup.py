"""Standalone backup CLI for Windows and Python 3.12+."""
import argparse
from collections import Counter
from contextlib import contextmanager
import json
import msvcrt
import logging
from pathlib import Path
import shutil
import subprocess
import tempfile
from inventory import inventory, check
from backup_layout import VERSION, REVIEW
from _shared.scripts.paths import filename, relative
from archive import sha, snapshot, rar, extract, package, preflight, check_recovery
from manifest import safe, publish, current as active_versions


@contextmanager
def exclusive(meta):
    # The OS releases the byte-range lock even after a crash.
    with safe(meta, 'running.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def report(*values, **kwargs):
    print(*values, flush=True)
    if logging.getLogger().handlers:
        logging.info(' '.join(map(str, values)))


def process(args, rows, empty, skipped):
    grouped = {name: [] for name in empty}
    for row in rows:
        grouped.setdefault(row[1].parts[0], []).append(row)
    if args.command in ('verify', 'restore'):
        grouped = {p.stem: [] for p in args.manifests.glob('*.json')
                   if not args.developer or p.stem in args.developer}
        if set(args.developer or []) - grouped.keys() or not grouped:
            raise ValueError('Missing developer manifest')
    failures = 0
    output_created = False
    for developer, items in grouped.items():
        file = check(args.manifests / (developer + '.json'))
        try:
            if file.with_suffix('.pending').exists() or file.with_suffix('.previous').exists():
                raise ValueError(f'Interrupted backup, inspect before continuing: {file}')
            data = json.loads(file.read_text('utf8')) if file.exists() else {}
            active = active_versions(data)
        except (ValueError, KeyError, OSError, TypeError, AttributeError) as e:
            report('ERROR', developer, e)
            failures += 1
            continue
        stats = Counter()
        if args.command in ('verify', 'restore'):
            versions = active if args.command == 'restore' else list(data.items())
            if args.item:
                versions = [(n, r) for n, r in versions if r['source'] == args.item]
                if not versions:
                    report('ERROR missing item', args.item)
                    failures += 1
            for index, (name, rec) in enumerate(versions, 1):
                report(f'[{index}/{len(versions)}]', args.command, name)
                try:
                    src = safe(args.target, name)
                    if sha(src) != rec['sha256']:
                        raise ValueError('SHA-256 mismatch')
                    if not rec['marker']:
                        rar(args, 't', src)
                        check_recovery(src)
                    if args.command == 'restore' or args.full:
                        # Stage beside the destination so even a failed extraction
                        # leaves the requested new output name available for retry.
                        staging = args.output.parent if args.command == 'restore' else None
                        if staging:
                            staging.mkdir(parents=True, exist_ok=True)
                        with tempfile.TemporaryDirectory(dir=staging) as tmp:
                            extract(args, src, rec, Path(tmp))
                            if args.command == 'restore':
                                dest = safe(args.output, rec['source'])
                                if not output_created:
                                    args.output.mkdir()
                                    output_created = True
                                dest.parent.mkdir(parents=True, exist_ok=True)
                                if dest.exists():
                                    raise FileExistsError(dest)
                                (Path(tmp) / dest.name).rename(dest)
                    stats['ok'] += 1
                except (OSError, ValueError, subprocess.CalledProcessError) as e:
                    stats['failed'] += 1
                    report('ERROR', name, e)
                    failures += 1
        current = set()
        active_paths = {rec['source'].casefold(): name for name, rec in active}
        for index, (p, rel, dest, marker, files) in enumerate(items, 1):
            name = dest.as_posix()
            current.add(name)
            try:
                out = safe(args.target, name)
                old = data.get(name)
                prior = active_paths.get(rel.as_posix().casefold())
                retire = prior if prior != name else None
                if retire:
                    if marker and dest.name.startswith(f'[{REVIEW}]'):
                        raise ValueError('Unresolved marker change. Check --index before replacing a known status')
                    previous = safe(args.target, retire)
                    if not previous.is_file() or previous.stat().st_size != data[retire]['bytes']:
                        raise ValueError(f'Missing or changed previous backup: {retire}')
                    if args.command == 'run' and sha(previous) != data[retire]['sha256']:
                        raise ValueError(f'Previous backup SHA-256 mismatch: {retire}')
                if out.exists() and not old:
                    raise ValueError('Unmanaged destination')
                state = {f.relative_to(p.parent).as_posix(): [st.st_size, st.st_mtime_ns, None]
                         for f, st in files.items()}
                if old and (old['source'] != rel.as_posix() or set(old['files']) - state.keys()):
                    raise ValueError('Source name changed or files removed. Check manually')
                if old and out.exists() and out.stat().st_size != old['bytes']:
                    raise ValueError('Backup size changed. Verify manually')
                rec = dict(marker=marker, source=rel.as_posix(), stats=state,
                           recovery=0 if marker else args.recovery)
                if args.full:
                    rec['files'] = snapshot(files, p.parent, True)
                if old and not old.get('historical') and out.exists() and all(old.get(k) == v for k,v in rec.items()):
                    if args.full and sha(out) != old['sha256']:
                        raise ValueError('Backup SHA-256 mismatch')
                    stats['skip'] += 1
                    continue
                action = 'update' if old else 'new'
                report(f'[{index}/{len(items)}]', action, name)
                if args.command == 'run':
                    with package(args, p, files, rec, out, old) as stage:
                        data = publish(file, data, name, rec, stage, out, retire=retire)
                    stats['input_bytes'] += sum(st.st_size for st in files.values())
                    stats['output_bytes'] += rec['bytes']
                stats[action] += 1
            except (OSError, ValueError, subprocess.CalledProcessError) as e:
                stats['failed'] += 1
                report('ERROR', name, e)
                failures += 1
        if args.command in ('plan', 'run'):
            input_paths = {row[1].as_posix() for row in items}
            for n in sorted(data.keys() - current):
                record = data[n]
                if any(Path(record["source"]).is_relative_to(path) for path in skipped):
                    continue
                if args.item and record['source'] != args.item:
                    continue
                if args.placeholders_only and not record['marker']:
                    continue
                if record.get('historical') or record['source'] in input_paths:
                    report('HISTORY retained', n)
                    stats['historical'] += 1
                else:
                    report('REVIEW retained', n)
                    stats['retained'] += 1
                    failures += 1
        report(developer, dict(stats), 'free_bytes', shutil.disk_usage(args.target).free)
    return int(bool(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['estimate','plan','run','verify','restore'])
    parser.add_argument('--target', type=Path)
    parser.add_argument('--source', type=Path, action='append')
    parser.add_argument('--index', type=Path, action='append', default=[],
                        help='Local media index JSON for ## markers (repeatable)')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--rar')
    parser.add_argument('--recovery', type=int, default=5, choices=range(1,101), metavar='1..100')
    parser.add_argument('--full', action='store_true')
    parser.add_argument('--placeholders-only', action='store_true')
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument('--all', action='store_true')
    scope.add_argument('--developer', nargs='+')
    parser.add_argument('--item', help='Source path relative to the collection root')
    a = parser.parse_args()
    errors = []
    if a.developer:
        names = [filename(name) for name in a.developer]
        if len(set(map(str.casefold, names))) != len(names):
            parser.error('Developer names collide on disk')
        a.developer = names
    if a.item:
        a.item = Path(relative(a.item)).as_posix()
        if not a.developer or len(a.developer) != 1 or not a.item.startswith(a.developer[0] + '/'):
            parser.error('--item requires one matching --developer')
    if a.placeholders_only and a.command in ('verify', 'restore'):
        parser.error('--placeholders-only is for scanning or backup')
    if a.index and a.command in ('verify', 'restore'):
        parser.error('--index is for scanning or backup')
    if a.command in ('estimate', 'plan', 'run') and not a.source:
        parser.error('Specify --source with the parent directory of the developers')
    roots = [p.resolve(strict=True) for p in (a.source or [])]
    rows, empty, skipped = [], [], {}
    if a.command in ('plan','run','estimate'):
        rows, errors, empty, skipped = inventory(roots, set(a.developer or []), a.placeholders_only,
                                                 indexes=a.index)
        for path, role in skipped.items():
            report(role.upper(), path)
        for developer in empty:
            report('EMPTY', developer)
        if a.item:
            rows = [r for r in rows if r[1].as_posix() == a.item]
            if not rows and not any(Path(a.item).is_relative_to(path) for path in skipped):
                errors.append('Missing item: ' + a.item)
        for _, rel, dest, marker, _ in rows:
            if marker and dest.name.startswith(f'[{REVIEW}]'):
                report('REVIEW marker', rel)
        for e in errors:
            report('REVIEW', e)
        report(len(rows),'items,',sum(x[3] for x in rows),'markers,',
              sum(st.st_size for row in rows for st in row[4].values()),'source bytes')
        if not rows and (not empty or a.item):
            return int(bool(errors))
        if a.command == 'estimate':
            for developer, count in sorted(Counter(r[1].parts[0] for r in rows).items()):
                subset = [r for r in rows if r[1].parts[0] == developer]
                markers = sum(r[3] for r in subset)
                report(developer, count-markers, 'archives,', markers, 'markers,',
                      sum(t.st_size for r in subset for t in r[4].values()), 'bytes')
            return int(bool(errors))
    if not a.target or not a.target.is_dir():
        parser.error('Provide an existing --target directory')
    a.target = a.target.resolve()
    def overlap(x,y):
        return x.is_relative_to(y) or y.is_relative_to(x)
    if any(overlap(r,a.target) for r in roots):
        parser.error('Source and target overlap')
    report('Free bytes', shutil.disk_usage(a.target).free)
    if a.command in ('restore','verify') or (a.command == 'run' and any(not row[3] for row in rows)):
        preflight(a)
    meta = safe(a.target,'.backup')
    a.manifests = safe(meta,'manifest')
    a.temp = safe(meta,'temp')
    if a.command == 'restore':
        if not a.output or a.output.exists() or any(overlap(a.output.resolve(),r) for r in roots+[a.target]):
            parser.error('Use a new --output outside the sources and target')
        a.output = a.output.resolve()
    elif a.output:
        parser.error('--output is for restore only')
    flag = safe(meta, VERSION)
    if meta.exists() and not (flag.is_file() and a.manifests.is_dir()):
        parser.error(f'Expected {VERSION} and manifest directory. Check the target layout.')
    if a.command in ('restore','verify') and not meta.exists():
        parser.error('Manifest directory missing')
    if a.command != 'run' or not rows:
        return process(a, rows, empty, skipped) or int(bool(errors))
    if not flag.is_file():
        if any(p.name.lower() not in ('$recycle.bin','system volume information') for p in a.target.iterdir()):
            parser.error('First run requires an empty target')
        meta.mkdir()
        flag.touch(exist_ok=False)
    a.manifests.mkdir(exist_ok=True)
    a.temp.mkdir(exist_ok=True)
    with exclusive(meta):
        logging.basicConfig(filename=safe(meta, 'backup.log'), encoding='utf8',
                            level=logging.INFO, format='%(asctime)s %(message)s')
        for message in errors:
            logging.warning(message)
        return process(a, rows, empty, skipped) or int(bool(errors))


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print('ERROR', error)
        raise SystemExit(1) from None
