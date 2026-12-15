#!/usr/bin/env python3
"""Publish a compact merchant feed (CSV) into the shop, brand directory and
Netlify Database.

Usage: python3 scripts/import-dream-pairs.py <feed.csv>

The pathway for single-merchant feeds carrying only the lean column set
(product_name, merchant_name, description, search_price, aw_deep_link): no
product id, image, currency or category columns. The product id and merchant
id come from the awin1.com pclick link, images stay empty (the client hides
missing photos), prices are USD and every row is filed under the Shoes
category. Everything downstream matches scripts/import-awin-slim.py: each row
becomes a searchable /shop/<slug> product, the brand is registered in /brands
when new, its /shop/brand/<slug>/ landing page is created or refreshed, and
the catalog is seeded into Netlify Database through an immutable, split
migration. Re-running with the same feed is a no-op.
"""
import csv
import datetime
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
os_chdir = None
import os
os.chdir(ROOT)

csv.field_size_limit(10 ** 8)
TODAY = datetime.date.today().isoformat()

spec = importlib.util.spec_from_file_location('slim', Path(__file__).with_name('import-awin-slim.py'))
slim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(slim)
cj = slim.cj
awin = slim.awin

REQUIRED = ('product_name', 'merchant_name', 'description', 'search_price', 'aw_deep_link')
CATEGORY = 'Shoes'
DEPT, KIND = awin.CATEGORY[CATEGORY]
CURRENCY = 'USD'


def read_feed(path, brand, merchant):
    known = slim.known_slugs()
    items = {}
    merchants = set()
    with open(path, encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        missing = [column for column in REQUIRED if column not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f'Feed is missing columns: {", ".join(missing)}')
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f'Ragged feed row for product {row.get("product_name")!r}')
            url = urlparse(row['aw_deep_link'].strip())
            query = parse_qs(url.query)
            mid, pid = query.get('m', [''])[0], query.get('p', [''])[0]
            if (url.scheme != 'https' or url.netloc != 'www.awin1.com' or 'pclick.php' not in url.path
                    or not mid.isdigit() or not pid.isdigit()):
                raise ValueError(f'Invalid affiliate link for product {pid!r}')
            merchants.add(mid)
            if not re.fullmatch(r'\d+(?:\.\d+)?', row['search_price'].strip()):
                raise ValueError(f'Invalid price for product {pid!r}')
            name = cj.clean_text(row['product_name']).strip().rstrip(',-– ').strip()
            description = ' '.join(row['description'].split())
            if not name or not pid:
                raise ValueError(f'Incomplete row for product {pid!r}')
            slug = known.get((mid, pid)) or f'awin-{cj.slugify(brand)}-{cj.slugify(name)[:90].strip("-")}-{mid}-{pid}'
            if slug in items:
                raise ValueError(f'Duplicate feed row for product {pid!r}')
            details = {'merchant': merchant, 'category': CATEGORY, 'type_slug': KIND,
                       'brand_slug': cj.slugify(brand), 'dept': DEPT}
            record = [name, row['search_price'].strip(), CURRENCY, brand, '',
                      row['aw_deep_link'].strip(), description, details]
            items[slug] = (slug, row, record, DEPT, KIND)
    if not items:
        raise ValueError('The feed contained no products')
    if len(merchants) > 1:
        raise ValueError(f'Feed spans several merchants: {sorted(merchants)}')
    return items, merchants.pop()


def write_migration(items, brand, merchant, mid):
    """Same lean, split seed migrations as the slim pathway, but with the
    feed's per-product descriptions."""
    payload = sorted((slug, record[0], record[1], record[2], record[7]['category'], dept, kind,
                      record[4], record[5], record[6])
                     for slug, _, record, dept, kind in items.values())
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:12]
    if list(Path('netlify/database/migrations').glob(f'*_import_dream_pairs_{fingerprint}*')):
        return
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d%H%M%S')
    parts = list(range(0, len(payload), 8000))
    for part, start in enumerate(parts, 1):
        # Each migration file needs a unique migration number (its leading timestamp),
        # so split parts get consecutive seconds.
        part_stamp = f'{int(stamp) + part - 1:014d}'
        name = f'{part_stamp}_import_dream_pairs_{fingerprint}_part{part}of{len(parts)}.sql'
        with (Path('netlify/database/migrations') / name).open('x', encoding='utf-8') as stream:
            if part == 1:
                stream.write(f'-- {brand} catalog CSV (Awin merchant {mid}).\n')
            stream.write('''INSERT INTO awin_catalog_products
  (slug, name, price, currency, brand, merchant, category, department, product_type, image_url, affiliate_url, description)
VALUES
''')
            values = []
            for slug, pname, price, currency, category, dept, kind, image, link, description in payload[start:start + 8000]:
                fields = (slug, pname, price, currency, brand, merchant, category, dept, kind, image, link, description)
                values.append('(' + ','.join(map(slim.sql, fields)) + ')')
            stream.write(',\n'.join(values))
            stream.write('''
ON CONFLICT (slug) DO UPDATE SET name=EXCLUDED.name, price=EXCLUDED.price, currency=EXCLUDED.currency,
  brand=EXCLUDED.brand, merchant=EXCLUDED.merchant, category=EXCLUDED.category, department=EXCLUDED.department,
  product_type=EXCLUDED.product_type, image_url=EXCLUDED.image_url, affiliate_url=EXCLUDED.affiliate_url,
  description=COALESCE(NULLIF(EXCLUDED.description, ''), awin_catalog_products.description);
''')


def main():
    feed = Path(sys.argv[1])
    brand = 'Dream Pairs'
    merchant = 'Dream Pairs'
    items, mid = read_feed(feed, brand, merchant)
    write_migration(items, brand, merchant, mid)
    slugs, new_pages, fresh = slim.publish(items, brand, merchant)
    slim.sitemaps(list(items), new_pages)
    print(f'{len(items):,} feed rows; {fresh:,} new products; {len(new_pages):,} new brand pages')


if __name__ == '__main__':
    main()
