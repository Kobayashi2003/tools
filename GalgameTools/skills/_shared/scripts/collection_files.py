"""Shared product boundaries and disc companion checks."""
from collections import defaultdict
from pathlib import Path, PureWindowsPath
import re

IMAGES = "jpg jpeg png webp bmp tif tiff avif gif jxl".split()
# Keep the order stable for backup labels. Descriptors by themselves are not media.
AUDIO = "wav flac tak tta ape alac wv mp3 wma m4a ogg opus aac dsf dff aiff".split()
DISC_FORMATS = "iso bin img mdf mds ccd cue log nrg chd mdx cdi cif d88 fdi cso".split()
DISC_METADATA = {"mds", "ccd", "cue", "log"}
DISC_DATA = [ext for ext in DISC_FORMATS if ext not in DISC_METADATA]
VIDEO = "m2ts mts ts mp4 mkv webm avi wmv mpg mpeg mov vob flv".split()
PACKAGES = "zip rar 7z".split()
MEDIA_PAYLOAD = frozenset(AUDIO + DISC_DATA + VIDEO + PACKAGES)
PRODUCT = re.compile(r'^(?:(?:#{1,2}|-{1,2}) +)?(?:\[[0-9X]{6}\]|「)', re.I)
PREFIX = re.compile(r'^(?:#{1,2}|-{1,2}) +')


def media_sections(layout):
    """Resolve the product roots and the one intermediate WEB classification level."""
    sections = {key: Path(layout[key]) for key in ("audio.main", "audio.web", "otherMedia")}
    branches = [Path(value) for key, value in layout.items() if key.startswith("audio.web") and key != "audio.web"]
    web = set(branches)
    if (not web or len(web) != len(branches) or len(set(sections.values())) != len(sections)
            or any(p.parent != sections["audio.web"] for p in web)):
        raise ValueError("Invalid media sections in collection-layout.toml")
    return sections, web


def needs_product_review(path, is_dir):
    """An unnamed grouping or loose descriptor cannot establish a backup unit."""
    return not PRODUCT.match(path.name) if is_dir else path.suffix[1:].lower() in DISC_METADATA


def suspect_group(entries):
    """A title-looking folder can contain products or standalone markers."""
    images = 0
    payload = False
    for path, directory, size in entries:
        if directory and PRODUCT.match(path.name):
            return True
        if not directory:
            payload |= path.suffix[1:].lower() in MEDIA_PAYLOAD
            kind = marker_kind(path, size)
            if kind in {"text", "extensionless"}:
                return True
            images += kind == "image"
    return images > 1 and not payload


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


def missing_companions(files):
    """One finding per missing member, including when IMG and SUB share a CCD."""
    groups = defaultdict(set)
    for path in files:
        groups[PureWindowsPath(path.with_suffix(""))].add(path.suffix.lower())
    for stem, extensions in groups.items():
        if ".mds" in extensions and not extensions.intersection({".mdf", ".iso"}):
            yield stem, ".mdf / .iso"
        if ".mdf" in extensions and ".mds" not in extensions:
            yield stem, ".mds"
        if ".ccd" in extensions and ".img" not in extensions:
            yield stem, ".img"
        if extensions.intersection({".img", ".sub"}) and ".ccd" not in extensions:
            yield stem, ".ccd"


def unrecognized_media_root(path):
    """An unhandled numbered media section must not be silently skipped."""
    return bool(re.match(r"^[23]\.\s*", path.name))
