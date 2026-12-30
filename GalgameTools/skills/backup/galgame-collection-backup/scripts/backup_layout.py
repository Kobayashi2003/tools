"""Flat backup names. The source path in the manifest is the restore authority."""
from collections import defaultdict
import json
from pathlib import Path
import re

from _shared.scripts.collection_files import IMAGES, PREFIX
from _shared.scripts.paths import filename_text

MEDIA = 'メディア'
BOOKS = '書籍'
VERSION = 'collection-v2'
REVIEW = '要確認'
RELATIONS = {'included': '収録済', 'reissued': '復刻有', 'alternate': '別版有'}
WEB_DATE = re.compile(r'^\[[0-9X]{6}\] *')


def load_relations(indexes):
    """A resolved entry may point to the owning album instead of the marker."""
    states = defaultdict(set)
    for path in indexes:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data, dict) or 'entries' not in data:
            raise ValueError(f'Invalid media index: {path}')
        for group in ('entries', 'resolvedEntries'):
            entries = data.get(group, [])
            if not isinstance(entries, list):
                raise ValueError(f'Invalid {group}: {path}')
            for item in entries:
                if not isinstance(item, dict):
                    raise ValueError(f'Invalid index entry: {path}')
                company = item.get('company') or data.get('company')
                title = item.get('title')
                state = item.get('localState')
                if not all(isinstance(x, str) and x for x in (company, title, state)):
                    raise ValueError(f'Missing company, title or state: {path}')
                states[filename_text(company), filename_text(title)].add(state)
    return {key: RELATIONS.get(next(iter(values)), REVIEW) for key, values in states.items()
            if len(values) == 1}


def marker_name(developer, name, relations):
    prefix = PREFIX.match(name)
    if not prefix:
        return '未所持', name
    original = name[prefix.end():]
    if len(prefix[0].rstrip()) == 1:
        return '購入済', original
    # A dot inside an extensionless product title is significant.
    path = Path(original)
    title = path.stem if path.suffix[1:].lower() in (*IMAGES, 'txt') else original
    return relations.get((developer, title), REVIEW), original


def destination(rel, paths, relations, archive_name=None):
    developer, section = rel.parts[:2]
    branch = Path(section)
    category = BOOKS if branch == paths['printMaterials'] else MEDIA
    prefix = ''
    if archive_name is None:
        status, name = marker_name(developer, rel.name, relations)
        prefix = f'[{status}]'
    else:
        name = archive_name
    if branch == paths['audio.web']:
        prefix += '[WEB]'
        name = WEB_DATE.sub('', name)
    dest = Path(developer, category, prefix + name)
    if len(dest.name.encode('utf-16-le')) > 510:
        raise ValueError(f'Name too long: {dest}')
    return dest
