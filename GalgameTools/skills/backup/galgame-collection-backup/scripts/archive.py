"""RAR creation, recovery record checks and content verification."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from inventory import members
from _shared.scripts.paths import relative


def preflight(args):
    exe = args.rar or shutil.which('rar.exe') or os.environ.get('RAR_EXE')
    if not exe:
        raise ValueError('Set --rar or RAR_EXE')
    args.rar = str(Path(exe).resolve(strict=True))
    banner = subprocess.run([args.rar, '-?'], capture_output=True, stdin=subprocess.DEVNULL)
    version = re.search(rb'RAR (\d+)\.(\d+)', banner.stdout + banner.stderr)
    if not version or int(version[1]) < 5:
        raise ValueError('RAR 5+ required')


def check_recovery(path):
    # Main archive header, RAR 5.0: optional extra/data sizes precede archive flags.
    with path.open('rb') as stream:
        def vint():
            value = 0
            for shift in range(0, 70, 7):
                byte = stream.read(1)
                if not byte:
                    break
                value |= (byte[0] & 127) << shift
                if byte[0] < 128:
                    return value
            raise ValueError('Invalid RAR header')

        if stream.read(8) != b'Rar!\x1a\x07\x01\x00':
            raise ValueError('Expected RAR5')
        stream.read(4)
        vint()
        if vint() != 1:
            raise ValueError('Missing archive header')
        flags = vint()
        for bit in (1, 2):
            if flags & bit:
                vint()
        if not vint() & 8:
            raise ValueError(f'Missing recovery record: {path}')


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def snapshot(files, base, full):
    return {p.relative_to(base).as_posix(): [p.stat().st_size, p.stat().st_mtime_ns,
            sha(p) if full else None] for p in files}


def rar(args, cmd, *params, cwd=None):
    exe = args.rar
    subprocess.run([exe, cmd, '-cfg-', '-p-', '-idq', *map(str, params)],
                   cwd=cwd, stdin=subprocess.DEVNULL, check=True)


def extract(args, archive, record, folder):
    if record['marker']:
        original = Path(relative(record['source'])).name
        shutil.copy2(archive, folder / original)
    else:
        rar(args, 'x', '-o-', archive, str(folder) + os.sep)
    actual = {p.relative_to(folder).as_posix(): sha(p) for p in members(folder)}
    if actual != {k: v[2] for k, v in record['files'].items()}:
        raise ValueError(f'Content mismatch: {archive}')


@contextmanager
def package(args, p, files, record, out, old):
    total = sum(x.st_size for x in files.values())
    if shutil.disk_usage(args.temp).free < total * (2.1 + record['recovery']/100):
        raise OSError('Insufficient space for staging and test extraction')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.temp) as tmp:
        stage = Path(tmp) / ('item.rar' if not record['marker'] else out.name)
        if record['marker']:
            shutil.copy2(p, stage)
        else:
            rar(args, 'a', '-ma5', '-s-', '-m3', f'-rr{args.recovery}p',
                '--', stage, './' + p.name, cwd=p.parent)
            rar(args, 't', stage)
            check_recovery(stage)
        if not args.full:
            record['files'] = snapshot(files, p.parent, True)
        if snapshot(list(members(p)), p.parent, False) != record['stats']:
            raise ValueError(f'Source changed: {p}')
        with tempfile.TemporaryDirectory(dir=tmp) as test:
            extract(args, stage, record, Path(test))
        record['sha256'] = sha(stage)
        record['bytes'] = stage.stat().st_size
        if old and out.exists() and sha(out) != old['sha256']:
            raise ValueError(f'Backup changed: {out}')
        yield stage
