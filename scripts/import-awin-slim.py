#!/usr/bin/env python3
"""Publish a slim Awin merchant feed (CSV) into the shop, brand directory and
Netlify Database.

Usage: python3 scripts/import-awin-slim.py <feed.csv> --brand "Aperturee" [--merchant "Aperturee"]

This is the pathway for future single-merchant feeds with the compact column
set (aw_deep_link, product_name, aw_product_id, merchant_image_url,
search_price, currency, category_name). Every row becomes a searchable
/shop/<slug> product, the brand is registered in /brands when it is new, its
/shop/brand/<slug>/ landing page is created or refreshed, and the catalog is
seeded into Netlify Database through an immutable migration. Afterwards the
shop_brand_ctas pathway links the brand's Journal article and its most
applicable Exclusive PDF into the shop. Re-running with the same feed is a
no-op.
"""
import argparse
import collections
import csv
import datetime
import hashlib
import html
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)

csv.field_size_limit(10 ** 8)
TODAY = datetime.date.today().isoformat()
IMG_SHARDS = 64

spec = importlib.util.spec_from_file_location('cj', Path(__file__).with_name('import-cj-links.py'))
cj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cj)
spec = importlib.util.spec_from_file_location('awin', Path(__file__).with_name('import-awin.py'))
awin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(awin)

REQUIRED = ('aw_deep_link', 'product_name', 'aw_product_id', 'merchant_image_url',
            'search_price', 'currency', 'category_name')

# Some merchant rows append feed metadata to the title, e.g.
# "... Backdrop, 15.48 USD, birthday backdrops, SZ-ZH0G871-D". Strip that tail.
JUNK_TAIL = re.compile(r'\s*,\s*\d+(?:\.\d+)?\s+[A-Z]{3},\s*[^,]+,\s*\S+\s*$')


def sql(s):
    return "'" + str(s).replace("'", "''") + "'"


def known_slugs():
    """(merchant id, product id) -> published slug, so repeated feeds keep the
    same product URL instead of duplicating it."""
    known = {}
    for path in ('data/products.txt', 'data/awin/products.txt'):
        if not Path(path).exists():
            continue
        for slug in Path(path).read_text(encoding='utf-8').splitlines():
            match = re.fullmatch(r'awin-.*-(\d+)-(\d+)', slug)
            if match:
                known.setdefault((match.group(1), match.group(2)), slug)
    return known


def read_feed(path, brand, merchant):
    known = known_slugs()
    items = {}
    merchants = set()
    with open(path, encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        missing = [column for column in REQUIRED if column not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f'Feed is missing columns: {", ".join(missing)}')
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f'Ragged feed row for product {row.get("aw_product_id")!r}')
            url = urlparse(row['aw_deep_link'].strip())
            query = parse_qs(url.query)
            mid, pid = query.get('m', [''])[0], query.get('p', [''])[0]
            if (url.scheme != 'https' or url.netloc != 'www.awin1.com' or 'pclick.php' not in url.path
                    or not mid.isdigit() or not pid.isdigit()):
                raise ValueError(f'Invalid affiliate link for product {pid!r}')
            merchants.add(mid)
            if not re.fullmatch(r'\d+(?:\.\d+)?', row['search_price'].strip()) or not re.fullmatch('[A-Z]{3}', row['currency'].strip()):
                raise ValueError(f'Invalid price or currency for product {pid!r}')
            name = JUNK_TAIL.sub('', cj.clean_text(row['product_name'])).strip().rstrip(',-– ').strip()
            image = row['merchant_image_url'].strip()
            category = row['category_name'].strip()
            if not name or not image or not category:
                raise ValueError(f'Incomplete row for product {pid!r}')
            if not image.startswith('https://'):
                raise ValueError(f'Non-https image for product {pid!r}')
            if category not in awin.CATEGORY:
                raise ValueError(f'Unmapped category {category!r} for product {pid!r}')
            slug = known.get((mid, pid)) or f'awin-{cj.slugify(brand)}-{cj.slugify(name)[:90].strip("-")}-{mid}-{pid}'
            if slug in items:
                raise ValueError(f'Duplicate feed row for product {pid!r}')
            dept, kind = awin.CATEGORY[category]
            details = {'merchant': merchant, 'category': category, 'type_slug': kind,
                       'brand_slug': cj.slugify(brand), 'dept': dept}
            record = [name, row['search_price'].strip(), row['currency'].strip(), brand, image,
                      row['aw_deep_link'].strip(), '', details]
            items[slug] = (slug, row, record, dept, kind)
    if not items:
        raise ValueError('The feed contained no products')
    if len(merchants) > 1:
        raise ValueError(f'Feed spans several merchants: {sorted(merchants)}')
    return items, merchants.pop()


def write_migration(items, brand, merchant, mid):
    """Lean, split seed migrations: no source_data dump, one file per ~8k rows
    so a single import never produces an oversized migration."""
    payload = sorted((slug, record[0], record[1], record[2], record[7]['category'], dept, kind,
                      record[4], record[5])
                     for slug, _, record, dept, kind in items.values())
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:12]
    if list(Path('netlify/database/migrations').glob(f'*_import_awin_slim_{fingerprint}*')):
        return
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d%H%M%S')
    parts = list(range(0, len(payload), 8000))
    for part, start in enumerate(parts, 1):
        # Each migration file needs a unique migration number (its leading timestamp),
        # so split parts get consecutive seconds.
        part_stamp = f'{int(stamp) + part - 1:014d}'
        name = f'{part_stamp}_import_awin_slim_{fingerprint}_part{part}of{len(parts)}.sql'
        with (Path('netlify/database/migrations') / name).open('x', encoding='utf-8') as stream:
            if part == 1:
                stream.write(f'-- {brand} catalog CSV (Awin merchant {mid}).\n')
            stream.write('''INSERT INTO awin_catalog_products
  (slug, name, price, currency, brand, merchant, category, department, product_type, image_url, affiliate_url, description)
VALUES
''')
            values = []
            for slug, name, price, currency, category, dept, kind, image, link in payload[start:start + 8000]:
                fields = (slug, name, price, currency, brand, merchant, category, dept, kind, image, link, '')
                values.append('(' + ','.join(map(sql, fields)) + ')')
            stream.write(',\n'.join(values))
            stream.write('''
ON CONFLICT (slug) DO UPDATE SET name=EXCLUDED.name, price=EXCLUDED.price, currency=EXCLUDED.currency,
  brand=EXCLUDED.brand, merchant=EXCLUDED.merchant, category=EXCLUDED.category, department=EXCLUDED.department,
  product_type=EXCLUDED.product_type, image_url=EXCLUDED.image_url, affiliate_url=EXCLUDED.affiliate_url,
  description=COALESCE(NULLIF(EXCLUDED.description, ''), awin_catalog_products.description);
''')


def merge_record(old, new):
    """Keep a richer previously published record where the slim feed is silent."""
    if old and old[6] and not new[6]:
        new[6] = old[6]
    return new


def publish(items, brand, merchant):
    prior = {slug for path in ('products.txt', 'data/products.txt')
             for slug in Path(path).read_text(encoding='utf-8').splitlines() if slug} if Path('data/products.txt').exists() else set()
    # New records land in a dedicated overlay (data/awin2) instead of rewriting
    # the large legacy shards, so an import's git footprint stays proportional
    # to the feed size. The client checks awin2 before awin and img.
    overlay = Path('data/awin2')
    overlay.mkdir(exist_ok=True)
    shards = {n: cj.read_json(str(overlay / f'{n}.json'), {}) for n in range(IMG_SHARDS)}
    groups = collections.defaultdict(list)
    for slug, (_, _, record, dept, kind) in items.items():
        old = shards[cj.shard_of(slug)].get(slug)
        shards[cj.shard_of(slug)][slug] = merge_record(old, record)
        bslug = cj.slugify(brand)
        for key in (f'brand-{bslug}', f'dept-{dept}', f'type-{kind}'):
            groups[key].append(slug)
    for n, data in shards.items():
        cj.write_json(str(overlay / f'{n}.json'), data)

    listing = [slug for path in ('products.txt', 'data/products.txt')
               for slug in Path(path).read_text(encoding='utf-8').splitlines() if slug]
    slugs = list(dict.fromkeys(list(items) + listing))
    for path in ('products.txt', 'data/products.txt', 'data/awin/products.txt'):
        path = Path(path)
        current = path.read_text(encoding='utf-8').splitlines() if path.exists() else []
        path.write_text('\n'.join(list(dict.fromkeys(list(items) + current))) + '\n', encoding='utf-8')

    for key, added in groups.items():
        path = Path('data/list') / f'{key}.json'
        current = cj.read_json(str(path), [])
        have = set(current)
        cj.write_json(str(path), current + [s for s in added if s not in have])

    # ---- brand registration: /brands and the brand landing page ----
    bslug = cj.slugify(brand)
    count = len(cj.read_json(f'data/list/brand-{bslug}.json', []))
    template = Path('shop/brand/3w/index.html').read_text(encoding='utf-8')
    template = re.sub(r'(<summary><span class="side-link side-heading">Shop by brand</span></summary>).*?(</details>)',
                      r'\1<a class="side-link sub" href="/brands/">Browse all brands</a>\2', template, flags=re.S)
    page = Path(f'shop/brand/{bslug}/index.html')
    new_pages = []
    if page.exists():
        text = page.read_text(encoding='utf-8')
        text = re.sub(r'<p class="muted">[\d,]+ products?</p>', f'<p class="muted">{count:,} products</p>', text, count=1)
        text = re.sub(r'content="Shop [\d,]+ ', f'content="Shop {count:,} ', text, count=1)
        cj.write_page(str(page), text)
    else:
        e = html.escape(brand, quote=True)
        body = cj.page_from(template, f'/shop/brand/{bslug}/', e, f'Shop {count:,} {e} products and deals.',
                            f'Shop {e}', f'{count:,} products', f'/data/list/brand-{bslug}.json')
        body = body.replace('class="side-link sub active"', 'class="side-link sub "')
        cj.write_page(str(page), body)
        new_pages.append(f'{cj.SITE}/shop/brand/{bslug}/')

    link = next(record[5] for _, _, record, _, _ in sorted(items.values()))
    try:
        parsed = urlparse(link)
        query = parse_qs(parsed.query)
        if 'pclick.php' in parsed.path:
            link = f'https://www.awin1.com/cread.php?awinmid={query["m"][0]}&awinaffid={query["a"][0]}'
    except (ValueError, KeyError):
        pass
    for path in ('brands.json', 'data/brands.json'):
        brands = cj.read_json(str(path), [])
        have = {cj.slugify(b[0]) for b in brands}
        if bslug not in have:
            brands.append([brand, link])
            cj.write_json(str(path), sorted(brands, key=lambda b: b[0].casefold()))
    cj.update_brand_directory({bslug: count}, {bslug: brand})
    return slugs, new_pages, len(set(items) - prior)


def sitemaps(slugs, pages):
    covered = set()
    for path in Path('.').glob('sitemap-*-products-*.xml'):
        covered.update(re.findall(r'<loc>https://dealuxapp\.com/shop/([^<]+)</loc>', path.read_text(encoding='utf-8')))
    todo = sorted(set(slugs) - covered)
    if todo:
        tag = hashlib.sha256('\n'.join(todo).encode()).hexdigest()[:12]
        name = f'sitemap-awin-products-export-{tag}.xml'
        Path(name).write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                              + ''.join(f'<url><loc>{cj.SITE}/shop/{html.escape(s)}</loc></url>\n' for s in todo)
                              + '</urlset>\n', encoding='utf-8')
        index = Path('sitemap-index.xml')
        xml = index.read_text(encoding='utf-8')
        if f'<loc>{cj.SITE}/{name}</loc>' not in xml:
            xml = xml.replace('</sitemapindex>', f'  <sitemap><loc>{cj.SITE}/{name}</loc><lastmod>{TODAY}</lastmod></sitemap>\n</sitemapindex>')
            index.write_text(xml, encoding='utf-8')
    shop = Path('sitemap-shop.xml')
    xml = shop.read_text(encoding='utf-8')
    # pages may already carry the site origin (publish() returns absolute URLs).
    add = ''.join(f'<url><loc>{url}</loc></url>\n'
                  for url in (url if url.startswith(cj.SITE) else cj.SITE + url for url in pages)
                  if f'<loc>{url}</loc>' not in xml)
    if add:
        shop.write_text(xml.replace('</urlset>', add + '</urlset>'), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('feed')
    parser.add_argument('--brand', required=True, help='Brand name as shown in the shop')
    parser.add_argument('--merchant', help='Merchant name when it differs from the brand')
    args = parser.parse_args()
    merchant = args.merchant or args.brand
    items, mid = read_feed(Path(args.feed), args.brand, merchant)
    write_migration(items, args.brand, merchant, mid)
    slugs, new_pages, fresh = publish(items, args.brand, merchant)
    sitemaps(list(items), new_pages)
    spec = importlib.util.spec_from_file_location('ctas', Path(__file__).with_name('shop_brand_ctas.py'))
    ctas = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ctas)
    ctas.main([cj.slugify(args.brand)])
    print(f'{len(items):,} feed rows; {fresh:,} new products; {len(new_pages):,} new brand pages')


if __name__ == '__main__':
    main()
