"""Resolve index-relative paths from the documented layout, independently of a collection drive."""
from pathlib import Path, PureWindowsPath
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from _shared.scripts.paths import filename, filename_text, relative

SKILL = Path(__file__).resolve().parents[1]


def index_paths(source):
    """Read the variable and path columns of the index layout table."""
    pairs = re.findall(r'^\|[^|]*\| `([\w.]+)` \| `([^`]+)`', source.read_text('utf8'), re.M)
    if len(dict(pairs)) != len(pairs):
        raise ValueError(f'Duplicate path in {source}')
    return dict(pairs)


PATHS = index_paths(SKILL / "references" / "audio-index-layout.md")
DEFAULT_PORT = 30771


def relative_path(name, **fields):
    template = PATHS["audioIndex." + name]
    for key, value in fields.items():
        if key == "developer":
            fields[key] = filename_text(value)
        elif key != "originalRelativePath" and re.search(r"[/\\]", value):
            raise ValueError(f"Unexpected separator in {key}")
    path = PureWindowsPath(relative(template.format(**fields)))
    if name.endswith("Html") and (len(path.parts) != 1 or path.suffix.lower() != ".html"):
        raise ValueError(f"Expected an HTML filename: {template}")
    return Path(*path.parts)


def combined_index_scope(title):
    for scope in ("部分整理", "完全整理"):
        if title == f"未所持の音声一覧（{scope}）":
            return scope
    return None


def output_filename(data):
    if not data.get("combined"):
        return str(relative_path("developerHtml"))
    title = data["title"]
    scope = combined_index_scope(title)
    return str(relative_path("combinedHtml", scope=scope)) if scope else filename(title + ".html")
