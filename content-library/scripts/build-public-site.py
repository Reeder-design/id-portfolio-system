"""Build one reviewed public release. Never copy the working directory wholesale."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
REVIEW = 'library-data/public-files.json'
CATALOG = ('library-data/items.json', 'library-data/options.json')
CARD_FIELDS = {
    'slug', 'title', 'content_type', 'format', 'summary', 'tools', 'tags', 'created', 'updated',
    'other_label', 'library_status', 'portfolio_status', 'thumbnail', 'thumbnail_icon', 'connected_urls',
}


def fail(message: str) -> None:
    raise SystemExit(f'FAIL: {message}')


def source(relative: str) -> Path:
    path = ROOT / relative
    if path.resolve() != path or not path.is_file():
        fail(f'Missing or linked file: {relative}')
    return path


def digest(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def review_files() -> dict[str, str]:
    """Compute a proposal only. Never create or overwrite the approval record."""
    catalog = source(CATALOG[0])
    items = json.loads(catalog.read_text(encoding='utf-8'))
    if not isinstance(items, list):
        fail('Invalid catalog')
    slugs = set()
    for item in items:
        slug = item.get('slug') if isinstance(item, dict) else None
        if not isinstance(slug, str) or not re.fullmatch('[a-z0-9]+(?:-[a-z0-9]+)*', slug) or slug in slugs:
            fail('Invalid or repeated item slug')
        slugs.add(slug)
        for name in ('index.html', 'item.json'):
            source(f'items/{slug}/{name}')
    folder = ROOT / 'items'
    if folder.is_symlink() or not folder.is_dir():
        fail('Expected a real items directory')
    result = {CATALOG[0]: digest(catalog)} if items else {}
    for path in sorted(folder.rglob('*')):
        relative = path.relative_to(ROOT).as_posix()
        if path.is_symlink():
            fail(f'Linked item path: {relative}')
        if path.is_dir() or relative == 'items/.gitkeep':
            continue
        parts = path.relative_to(folder).parts
        if (len(parts) < 2 or parts[0] not in slugs
                or any(p.startswith('.') for p in parts)
                or path.suffix.lower() in {'.key', '.pem', '.p12', '.sqlite', '.db', '.env', '.bak'}
                or (parts[1:] not in [('item.json',), ('index.html',)]
                    and parts[1] not in {'assets', 'preview', 'source'})):
            fail(f'Unexpected item file: {relative}')
        result[relative] = digest(source(relative))
    return result


def approved_files() -> dict[str, str]:
    files = review_files()
    if json.loads(source(REVIEW).read_text(encoding='utf-8')) != files:
        fail('The item files have changed. Review the public file list before publishing.')
    return files


def build(output: Path, *, catalog_only: bool = False) -> Path:
    output = output.expanduser()
    if output.is_symlink() or output.resolve().is_relative_to(ROOT.parent):
        fail('Choose a new directory outside the repository.')
    approved = approved_files()
    paths = list(CATALOG)
    if not catalog_only:
        paths.extend(name for name in approved if name.startswith('items/')
                     and not (len(Path(name).parts) == 3 and name.endswith('/item.json')))
    for name in paths:
        source(name)
    if output.exists():
        fail('Choose a fresh output directory. Existing files are never removed.')
    # Publish the minimum data needed by the cards, even if a record gains new fields.
    raw = source(CATALOG[0]).read_bytes()
    if approved.get(CATALOG[0]) and hashlib.sha256(raw).hexdigest() != approved[CATALOG[0]]:
        fail('The catalog changed during export.')
    if not approved and json.loads(raw) != []:
        fail('The catalog is no longer empty.')
    visitor_items = []
    for item in json.loads(raw):
        card = {key: value for key, value in item.items() if key in CARD_FIELDS}
        if 'connected_urls' in card:
            card['connected_urls'] = [
                {key: link[key] for key in ('label', 'url')} for link in card['connected_urls']
            ]
        visitor_items.append(card)
    options = json.loads(source(CATALOG[1]).read_text(encoding='utf-8'))
    output.mkdir(parents=True)
    cards, settings = (output / name for name in CATALOG)
    cards.parent.mkdir()
    cards.write_text(json.dumps(visitor_items, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    settings.write_text(json.dumps({'content_types': options['content_types']}, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    for name in paths[len(CATALOG):]:
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source(name), target)
        if name in approved and digest(target) != approved[name]:
            fail('An item changed during export. Discard this incomplete export.')
    print(f'Exported {len(paths)} files to {output}')
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--output', type=Path, help='New directory for reviewed visitor data, item pages and downloads')
    actions.add_argument('--portfolio-catalog', type=Path, help='New directory with the two visitor JSON files only')
    actions.add_argument('--review', action='store_true', help='Print proposed paths and digests for human review')
    actions.add_argument('--check', action='store_true', help='Check approval without writing any files')
    args = parser.parse_args()
    if args.review:
        print(json.dumps(review_files(), indent=2, sort_keys=True))
    elif args.check:
        approved_files()
        print('Public item list matches the reviewed files.')
    else:
        build(args.output or args.portfolio_catalog, catalog_only=bool(args.portfolio_catalog))
