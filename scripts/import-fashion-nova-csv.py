#!/usr/bin/env python3
"""Merge a Fashion Nova catalog CSV into the Dealux shop and brand directory.

Usage: python3 scripts/import-fashion-nova-csv.py <catalog.csv>
       python3 scripts/update-counts.py

The CSV has the columns name, brand, description, price, image_url,
affiliate_url, category. Every row is published under the existing
"Fashion Nova" brand (slug fashion-nova), so the new products are merged with
the brand's existing shop listing rather than creating a second brand. Products
are stored through the same shards, Netlify Database migration, brand/department/
type lists and sitemaps used by import-awin-export.py. The brand's standalone
catalog (data/fashion-nova-affiliate.json) also receives the new product paths.
"""
import csv
import importlib.util
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
MERCHANT = 'Fashion Nova'
BRAND_SLUG = 'fashion-nova'
AFFILIATE_PREFIX = 'https://www.fashionnova.com/'


def _load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f'{name}.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


export = _load('import-awin-export')
cj, awin = export.cj, export.awin


PRICE_NULLABLE = 'ALTER TABLE awin_catalog_products ALTER COLUMN price DROP NOT NULL;\n'


def read_rows(path):
    items = {}
    # Rows already published by an earlier run of this import are updated in place;
    # only collisions with the legacy catalog are rejected.
    existing = set(export.read_slugs(ROOT / 'data/products.txt'))
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            name = cj.clean_text(row['name'])
            url = (row['affiliate_url'] or '').strip()
            if not name or not url.startswith(AFFILIATE_PREFIX) or urlparse(url).scheme != 'https':
                raise ValueError(f'Invalid row: {name!r} {url!r}')
            if cj.clean_text(row['brand']).casefold() != MERCHANT.casefold():
                raise ValueError(f'Unexpected brand for {name!r}: {row["brand"]!r}')
            slug = f'{BRAND_SLUG}-{cj.slugify(name)[:110].strip("-")}'
            if slug in items or slug in existing:
                raise ValueError(f'Duplicate product slug: {slug}')
            category = (row['category'] or '').strip()
            dept, kind = awin.CATEGORY.get(category, ('clothing', 'clothing-other'))
            price = (row['price'] or '').strip() or None
            image = (row['image_url'] or '').strip()
            if image and urlparse(image).scheme != 'https':
                image = ''
            description = cj.clean_text(row['description'])
            # Raw values keyed by the feed field names the migration reads.
            raw = {
                'product_name': name,
                'search_price': price,
                'currency': 'USD' if price else '',
                'merchant_name': MERCHANT,
                'category_name': category,
                'aw_deep_link': url,
                'description': description,
            }
            details = {'merchant': MERCHANT, 'category': category, 'type_slug': kind, 'brand_slug': BRAND_SLUG}
            record = [name, price or '', 'USD' if price else '', MERCHANT, image, url, description, details]
            items[slug] = (slug, raw, record, dept, kind)
    if not items:
        raise ValueError('The catalog contained no products')
    return items


def publish(items):
    """Same publishing steps as import-awin-export.main, for rows that have no Awin ids."""
    # price is NOT NULL on the table; this feed has no prices, so relax it first.
    export.write_migration(sorted(items.values()), prelude=PRICE_NULLABLE)
    export.OUT.mkdir(exist_ok=True)
    buckets = {}
    for slug, _, record, _, _ in items.values():
        buckets.setdefault(cj.shard_of(slug), {})[slug] = record
    for bucket, records in buckets.items():
        dest = export.OUT / f'{bucket}.json'
        current = cj.read_json(dest, {})
        current.update(records)
        export.write(dest, '{\n' + ',\n'.join(json.dumps(slug) + ':' + json.dumps(rec, ensure_ascii=False, separators=(',', ':'))
                                             for slug, rec in sorted(current.items())) + '\n}\n')
    previous = export.read_slugs(export.OUT / 'products.txt')
    listing = list(dict.fromkeys([*items, *previous]))
    export.write(export.OUT / 'products.txt', '\n'.join(listing) + '\n')
    pages = export.publish_groups(items)
    print(f'{len(items):,} Fashion Nova products merged; {len(pages):,} new brand pages')


def merge_brand_catalog(items):
    """Append the new product paths to the brand's standalone catalog list."""
    path = ROOT / 'data/fashion-nova-affiliate.json'
    current = json.loads(path.read_text(encoding='utf-8'))
    known = {p for _, p in current}
    added = []
    for _, raw, record, _, _ in items.values():
        link = raw['aw_deep_link']
        route = link[len(AFFILIATE_PREFIX):]
        if route not in known:
            # Third field: the product image URL, when the feed provides one.
            entry = [raw['product_name'], route] + ([record[4]] if record[4] else [])
            added.append(entry)
            known.add(route)
    current.extend(added)
    path.write_text(json.dumps(current, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'{len(added):,} entries added to the brand catalog list')


def main(path):
    items = read_rows(path)
    publish(items)
    merge_brand_catalog(items)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]).resolve())
