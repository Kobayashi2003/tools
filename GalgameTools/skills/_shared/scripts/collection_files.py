"""Recognize named audio placeholders."""
import re

IMAGES = "jpg jpeg png webp bmp tif tiff avif gif jxl".split()
PRODUCT = re.compile(r'^(?:(?:#{1,2}|-{1,2}) +)?(?:\[[0-9X]{6}\]|「)', re.I)
PREFIX = re.compile(r'^(?:#{1,2}|-{1,2}) +')


def marker_kind(path, size, *, short_name=False):
    """Called only for loose files. A dot in a Japanese product title is common."""
    if not short_name and not PRODUCT.match(path.name):
        return None
    suffix = path.suffix[1:].lower()
    if suffix in IMAGES:
        return 'image' if size else None
    if size == 0:
        if suffix == 'txt':
            return 'text'
        if not suffix or path.name.endswith('」') or re.search(r'(?i)\bvol\.\d+$', path.name):
            return 'extensionless'
    return None
