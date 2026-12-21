"""Resolve index-relative paths from the documented layout, independently of a collection drive."""
from pathlib import Path, PureWindowsPath
import re

SKILL = next(p for p in Path(__file__).resolve().parents if (p / "SKILL.md").is_file())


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
    relative = PureWindowsPath(template.format(**fields))
    if relative.anchor or not relative.parts or ".." in relative.parts or ":" in str(relative):
        raise ValueError(f"Invalid index-relative path: {template}")
    if name.endswith("Html") and (len(relative.parts) != 1 or relative.suffix.lower() != ".html"):
        raise ValueError(f"Expected an HTML filename: {template}")
    return Path(*relative.parts)


def combined_index_scope(title):
    for scope in ("部分整理", "完全整理"):
        if title in (f"{scope} 缺失音声索引", f"未所持の音声一覧（{scope}）"):
            return scope
    return None


def output_filename(data):
    if not data.get("combined"):
        return str(relative_path("publisherHtml"))
    title = data["title"]
    scope = combined_index_scope(title)
    return str(relative_path("combinedHtml", scope=scope)) if scope else title + ".html"
