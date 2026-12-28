"""Resolve collection destinations and project resources without changing the working directory."""
import argparse
import os
from pathlib import Path, PureWindowsPath
import re
import sys
import tomllib

SHARED = Path(__file__).resolve().parent.parent
LAYOUT = SHARED / "layout"
SKILLS_ROOT = SHARED.parent
ROOTS = ("collection", "nukige", "workspace")
ROOT_PREFIX = re.compile(r"^\$\{roots\.(\w+)\}/")
FIELD = re.compile(r"\{(\w+)\}")


# Apply the same character map as convert-to-filename.ps1 to labels, never to paths.
FULLWIDTH = str.maketrans(r'\/:*?"<>|', '＼／：＊？＂＜＞｜')
RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]) *(?:\.|$)", re.I)
LABELS = {"member", "developer", "title", "productName", "purpose", "patchPackageName", "archiveName"}


def filename_text(value):
    """Convert a label before adding any prefix or extension."""
    return re.sub(r"\r\n?|\n", "_", value).translate(FULLWIDTH)


def filename(value):
    """Return one complete, safe component, without touching the clipboard or disk."""
    return relative(filename_text(value))


def absolute(value):
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Expected an absolute path without '..': {value!r}")
    return path


def relative(value):
    if (not value or PureWindowsPath(value).anchor or re.search(r'[\x00-\x1f:*?"<>|]', value)
            or any(part in ("", ".", "..") or part.endswith((" ", ".")) or RESERVED.match(part)
                   for part in re.split(r"[\\/]", value))):
        raise ValueError(f"Unsafe relative path: {value!r}")
    return value


def split_template(value):
    match = ROOT_PREFIX.match(value)
    base = match[1] if match else None
    tail = value[match.end():] if match else value
    if (base and base not in ROOTS) or re.search(r"[${}]", FIELD.sub("", tail)):
        raise ValueError(f"Invalid template: {value}")
    return base, relative(tail)


def layout_paths():
    with (LAYOUT / "collection-layout.toml").open("rb") as stream:
        entries = tomllib.load(stream)["paths"]
    for value in entries.values():
        split_template(value)
    return entries


def documents():
    for folder, dirs, files in os.walk(SKILLS_ROOT):
        dirs[:] = sorted(d for d in dirs if not d.startswith((".", "__")))
        for name in sorted(files):
            if name.endswith(".md"):
                yield Path(folder) / name


def catalog():
    result = {}
    for file in documents():
        if file.name != "SKILL.md":
            continue
        header = file.read_text("utf8").split("---", 2)
        name = re.search(r"^name: *([a-z0-9-]+) *$", header[1], re.M) if len(header) == 3 and not header[0] else None
        if not name or name[1] in result:
            raise ValueError(f"Missing or duplicate skill name: {file}")
        result[name[1]] = file
    return result


def resource(alias, skills=None):
    name = alias.partition("#")[0]
    if name.startswith("@skill:"):
        return (catalog() if skills is None else skills)[name.removeprefix("@skill:")]
    if not name.startswith("@skills/"):
        raise ValueError(f"Unknown resource: {name}")
    path = (SKILLS_ROOT / relative(name.removeprefix("@skills/"))).resolve(strict=True)
    if not path.is_relative_to(SKILLS_ROOT):
        raise ValueError(f"Outside skills: {alias}")
    return path


class Paths:
    def __init__(self, config=SHARED / ".local" / "paths.toml", env=None):
        self.config = config
        self.env = os.environ if env is None else env

    def root(self, key):
        if key not in ROOTS:
            raise KeyError(key)
        variable = f"GALGAME_{key.upper()}_ROOT"
        if variable in self.env:
            return absolute(self.env[variable])
        if self.config.exists():
            with self.config.open("rb") as stream:
                roots = tomllib.load(stream)["roots"]
            if roots.keys() - set(ROOTS):
                raise ValueError(f"Unknown root in {self.config}")
            if roots.get(key):
                return absolute(roots[key])
        raise ValueError(f"Set {variable} or roots.{key} in {self.config}")

    def resolve(self, key, *, base=None, **fields):
        """Substitute supplied fields only. Unresolved item fields stay in the template."""
        root, template = split_template(layout_paths()[key])
        if base is not None:
            parent = absolute(base)
        elif root:
            parent = self.root(root)
        else:
            raise ValueError(f"{key} requires an explicit base")
        # A BOX member scopes the medium or patch family, not the package name.
        if "member" in fields and (key.startswith("patch.") or key in {
            "gameDisc.directory", "gameFiles.directory", "gameDisc.materials",
        }):
            category, *tail = PureWindowsPath(template).parts
            template = "/".join((category, "{member}", *tail))
        unknown = fields.keys() - set(FIELD.findall(template))
        if unknown:
            raise ValueError(f"Unknown fields for {key}: {sorted(unknown)}")
        for name, value in fields.items():
            if value is None or (value == "" and name not in ("methodSuffix", "markerPrefix")):
                raise ValueError(f"Invalid filename field: {name}")
            text = str(value)
            if name in LABELS:
                text = filename_text(text)
            elif re.search(r"[/\\]", text):
                raise ValueError(f"Unexpected separator in {name}")
            fields[name] = text
        result = FIELD.sub(lambda m: fields.get(m[1], m[0]), template)
        return parent / relative(result)

    def check_target(self, target):
        """Reject overlap in either direction, including existing directory links."""
        target = absolute(target).resolve()
        live = self.resolve("save.live").resolve()
        if target.is_relative_to(live) or live.is_relative_to(target):
            raise ValueError(f"Overlaps live saves: {target}")
        return target


paths = Paths()


def main():
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", nargs="?", help="roots.NAME, layout key, @skills/file or @skill:name")
    parser.add_argument("--base", type=Path)
    parser.add_argument("--field", action="append", default=[], metavar="NAME=VALUE")
    parser.add_argument("--filename", help="Convert a single file or folder name")
    parser.add_argument("--check-target", type=Path, help="Check an absolute destination against save.live")
    args = parser.parse_args()
    try:
        if args.filename is not None:
            if args.key or args.base or args.field or args.check_target:
                parser.error("--filename takes only one name")
            print(filename(args.filename))
        elif args.check_target:
            if args.key or args.base or args.field:
                parser.error("--check-target takes only a destination")
            print(paths.check_target(args.check_target))
        elif not args.key:
            parser.error("supply a key or --check-target")
        elif args.key.startswith(("@", "roots.")):
            if args.field or args.base:
                parser.error("--base and --field apply only to layout keys")
            print(resource(args.key) if args.key.startswith("@") else paths.root(args.key[6:]))
        else:
            fields = dict(item.split("=", 1) for item in args.field)
            if len(fields) != len(args.field):
                parser.error("duplicate field")
            print(paths.resolve(args.key, base=args.base, **fields))
    except (KeyError, ValueError, OSError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
