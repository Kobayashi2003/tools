"""Read the collection layout and recognize named audio placeholders."""
from pathlib import Path
import re

IMAGES = "jpg jpeg png webp bmp tif tiff avif gif jxl".split()
PRODUCT = re.compile(r'^(?:(?:#{1,2}|-{1,2}) +)?(?:\[[0-9X]{6}\]|「)', re.I)
PREFIX = re.compile(r'^(?:#{1,2}|-{1,2}) +')


def layout_paths(source=Path(__file__).with_name('collection-layout.md')):
    """Read the variable and path columns of a collection or index layout table."""
    pairs = re.findall(r'^\|[^|]*\| `([\w.]+)` \| `([^`]+)`', source.read_text('utf8'), re.M)
    if len(dict(pairs)) != len(pairs):
        raise ValueError(f'Duplicate path in {source}')
    return dict(pairs)


def marker_kind(path, size):
    """Called only for loose files. A dot in a Japanese product title is common."""
    if not PRODUCT.match(path.name):
        return None
    suffix = path.suffix[1:].lower()
    if suffix in IMAGES:
        return 'image' if size else None
    if size == 0:
        if suffix == 'txt':
            return 'text'
        if not suffix or path.name.endswith('」') or re.search(r'(?i)\bvol\.\d+$', path.name):
            return 'legacy'
    return None
