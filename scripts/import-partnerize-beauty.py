#!/usr/bin/env python3
"""Import the Partnerize beauty catalogue (beautymora + strawberrynet) into the static shop.

Usage: python3 scripts/import-partnerize-beauty.py [path/to/feed.csv]

Every row becomes a shop item at /shop/beauty-<brand>-<name>-<hash>, keeping the
Partnerize affiliate click URL, name, price, currency and image untouched. Each
item is filed under two axes:

  * the brand parsed from the product name (the text before the first " - "),
  * the category carried in the feed's description column.

Brand and category landing pages, their product lists, the brand directory and
the sitemaps are all updated in place. Re-running with the same CSV is a clean
sync (this feed's own items are replaced) rather than a growing append.
"""
import csv
import bisect
import hashlib
import html
import importlib.util
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cj = _load('import-cj-links')

DEFAULT_FEED = 'data/feeds/dealux-beauty-all-22921.csv'
MANIFEST = Path('data/beauty/products.txt')
DEPARTMENT = 'hair-beauty'
SITE = cj.SITE

# The shop publishes a fixed number of files, so the beauty feed is curated down to the items
# with the best blend of an attractive price and a well-represented brand; the long tail of
# expensive, obscure listings is dropped. Re-running keeps the same deterministic selection.
DROP_COUNT = 10000

# Promotional prefixes the merchant puts in front of a real brand name.
BRAND_JUNK = [
    re.compile(r'^\*+\s*(?:flash\s+offer|flash\s+sale|deal)\s*\*+[\s:-]*', re.I),
    re.compile(r'^[\[\(]+\s*(?:deal|flash\s+offer|flash\s+sale|bundle|top\s*pick|oferta|offer|sale|'
               r'best\s*seller|bestseller|exclusive|must\s*have|hot|new)\s*[\]\)]+[\s:-]*', re.I),
    re.compile(r'^(?:deal|flash\s+offer|flash\s+sale|bundle)\s*[\s:-]+', re.I),
]


def clean_brand(name):
    brand = cj.clean_text(name)
    for pattern in BRAND_JUNK:
        brand = pattern.sub('', brand).strip()
    return brand or cj.clean_text(name)


def split_brand(name):
    """Return (brand, remainder). The feed uses "<brand> - <product>" when it splits."""
    match = re.match(r'^(.+?)\s+-\s*(.+)$', name)
    if match:
        return clean_brand(match.group(1)), match.group(2).strip()
    # Some rows glue the dash straight onto the brand: "BBIA- Last Auto Gel Eyeliner - 0.3g".
    match = re.match(r'^([A-Za-z0-9][^-]*?)-\s+(.+)$', name)
    if match:
        return clean_brand(match.group(1)), match.group(2).strip()
    return None, name


def build_brands(rows):
    """Map a lowercased brand key to its most common display spelling."""
    variants = defaultdict(Counter)
    known = {}
    for row in rows:
        brand, _ = split_brand(row['name'])
        if brand:
            key = cj.slugify(brand)
            variants[key][brand] += 1
            known.setdefault(key, brand.lower())
    return {key: counter.most_common(1)[0][0] for key, counter in variants.items()}, known


def brand_for(name, brands, known):
    brand, remainder = split_brand(name)
    if brand:
        return brands.get(cj.slugify(brand), brand), remainder
    slugged = cj.slugify(name)
    matches = [key for key in known if slugged.startswith(f'{key}-')]
    if matches:
        key = min(matches, key=len)
        return brands.get(key, known[key]), name
    return cj.clean_text(name.split()[0]), name


def normalize_brands(items):
    """Fold product-line labels ("COSRX ... Cream") back into the parent brand ("COSRX")."""
    counters = defaultdict(Counter)
    for item in items:
        counters[item['brand_slug']][item['brand']] += 1
    keys = set(counters)
    display = {key: counter.most_common(1)[0][0] for key, counter in counters.items()}
    remap = {}
    for child in keys:
        parents = [parent for parent in keys if parent != child and child.startswith(parent + '-')]
        if parents:
            remap[child] = min(parents, key=len)

    def resolve(key):
        while key in remap:
            key = remap[key]
        return key

    for item in items:
        parent = resolve(item['brand_slug'])
        if parent != item['brand_slug']:
            item['brand'] = display.get(parent, item['brand'])
            item['brand_slug'] = parent


def build_items(rows):
    brands, known = build_brands(rows)
    parsed = []
    for row in rows:
        name = cj.clean_text(row['name'])
        link = (row['affiliate_url'] or '').strip()
        price = (row['price'] or '').strip()
        image = (row['image_url'] or '').strip()
        if not name or not link or not re.fullmatch(r'\d+(?:\.\d+)?', price):
            continue
        if not re.fullmatch('[A-Z]{3}', (row['currency'] or '').strip()):
            continue
        brand, remainder = brand_for(name, brands, known)
        category = cj.clean_text(row['description']) or 'Beauty product'
        parsed.append((name, link, price, row['currency'].strip(), image, brand, remainder, category))

    # Build once so the product-line labels can be folded into parent brands, then
    # rebuild the slugs so both the URL and the grouping use the final brand.
    provisional = []
    for name, link, price, currency, image, brand, remainder, category in parsed:
        digest = hashlib.sha1(link.encode('utf-8')).hexdigest()[:8]
        base = '-'.join(['beauty', cj.slugify(brand),
                         cj.slugify(remainder or name)[:70].strip('-')]).strip('-')
        provisional.append(dict(slug=f'{base}-{digest}', brand=brand, brand_slug=cj.slugify(brand)))

    normalize_brands(provisional)
    final = {item['slug']: item for item in provisional}

    items = {}
    for (name, link, price, currency, image, brand, remainder, category), built in zip(parsed, provisional):
        item = final[built['slug']]
        final_brand = item['brand']
        digest = hashlib.sha1(link.encode('utf-8')).hexdigest()[:8]
        name_slug = cj.slugify(remainder or name)
        if name_slug == item['brand_slug'] or name_slug.startswith(item['brand_slug'] + '-'):
            name_slug = name_slug[len(item['brand_slug']):].lstrip('-')
        base = '-'.join(['beauty', item['brand_slug'], name_slug[:70].strip('-')]).strip('-')
        slug = f'{base}-{digest}'
        details = {'merchant': 'Partnerize', 'category': category, 'type_slug': cj.slugify(category),
                   'brand_slug': item['brand_slug'], 'product_brand': final_brand}
        record = [name, price, currency, final_brand, image, link, category, details]
        items[slug] = dict(slug=slug, brand=final_brand, brand_slug=item['brand_slug'],
                           category=category, type_slug=cj.slugify(category), record=record)
    return items


def write_products(items, slugs, previous):
    shards = {n: cj.read_json(f'data/img/{n}.json', {}) for n in range(cj.IMG_SHARDS)}
    for shard in shards.values():
        for stale in [s for s in shard if s in previous]:
            del shard[stale]
    for slug, item in items.items():
        shards[cj.shard_of(slug)][slug] = item['record']
    for n, data in shards.items():
        cj.write_json(f'data/img/{n}.json', data)

    for path in ('data/products.txt', 'products.txt'):
        lines = [s for s in Path(path).read_text(encoding='utf-8').splitlines() if s and s not in previous]
        Path(path).write_text('\n'.join(lines + slugs) + '\n', encoding='utf-8')

    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text('\n'.join(slugs) + '\n', encoding='utf-8')


def sync_lists(items, slugs, previous):
    # Drop this feed's old membership from every list before re-adding it.
    for path in list(Path('data/list').glob('brand-*.json')) + list(Path('data/list').glob('type-*.json')) \
            + [Path('data/list/dept-%s.json' % DEPARTMENT)]:
        current = cj.read_json(path, [])
        trimmed = [s for s in current if s not in previous]
        if trimmed != current:
            cj.write_json(path, trimmed)

    groups = defaultdict(list)
    for item in items.values():
        groups[f"brand-{item['brand_slug']}"].append(item['slug'])
        groups[f"type-{item['type_slug']}"].append(item['slug'])
    groups[f'dept-{DEPARTMENT}'] = list(slugs)
    for name, added in groups.items():
        path = Path(f'data/list/{name}.json')
        current = cj.read_json(path, [])
        have = set(added)
        cj.write_json(path, added + [s for s in current if s not in have])


def brand_links(items):
    links = {}
    for item in items.values():
        links.setdefault(item['brand_slug'], item['record'][5])
    return links


def publish_brand_pages(brand_names, items):
    template = Path('shop/brand/3w/index.html').read_text(encoding='utf-8')
    template = re.sub(r'(<summary><span class="side-link side-heading">Shop by brand</span></summary>).*?(</details>)',
                      r'\1<a class="side-link sub" href="/brands/">Browse all brands</a>\2', template, flags=re.S)
    counts = {}
    new_pages = []
    for bslug, name in sorted(brand_names.items()):
        count = len(cj.read_json(f'data/list/brand-{bslug}.json', []))
        counts[bslug] = count
        path = Path(f'shop/brand/{bslug}/index.html')
        if path.exists():
            text = path.read_text(encoding='utf-8')
            text = re.sub(r'<p class="muted">[\d,]+ products?</p>', f'<p class="muted">{count:,} products</p>', text, count=1)
            text = re.sub(r'content="Shop [\d,]+ ', f'content="Shop {count:,} ', text, count=1)
            cj.write_page(str(path), text)
        else:
            escaped = html.escape(name, quote=True)
            page = cj.page_from(template, f'/shop/brand/{bslug}/', escaped,
                                f'Shop {count:,} {escaped} products and deals.',
                                f'Shop {escaped}', f'{count:,} products', f'/data/list/brand-{bslug}.json')
            page = page.replace('class="side-link sub active"', 'class="side-link sub "')
            cj.write_page(str(path), page)
            new_pages.append(f'{SITE}/shop/brand/{bslug}/')
    return counts, new_pages


def publish_type_pages(items):
    template = Path('shop/brand/3w/index.html').read_text(encoding='utf-8')
    template = re.sub(r'(<summary><span class="side-link side-heading">Shop by brand</span></summary>).*?(</details>)',
                      r'\1<a class="side-link sub" href="/brands/">Browse all brands</a>\2', template, flags=re.S)
    names = {}
    for item in items.values():
        names[item['type_slug']] = item['category']
    counts = {}
    new_pages = []
    for tslug, name in sorted(names.items()):
        count = len(cj.read_json(f'data/list/type-{tslug}.json', []))
        counts[tslug] = count
        path = Path(f'shop/type/{tslug}/index.html')
        if path.exists():
            text = path.read_text(encoding='utf-8')
            text = re.sub(r'<p class="muted">[\d,]+ products?</p>', f'<p class="muted">{count:,} products</p>', text, count=1)
            cj.write_page(str(path), text)
        else:
            escaped = html.escape(name, quote=True)
            page = cj.page_from(template, f'/shop/type/{tslug}/', escaped,
                                f'Shop {count:,} {escaped} products and deals.',
                                escaped, f'{count:,} products', f'/data/list/type-{tslug}.json',
                                active=f'/shop/type/{tslug}/')
            cj.write_page(str(path), page)
            new_pages.append(f'{SITE}/shop/type/{tslug}/')
    return counts, new_pages


def update_brands_json(items, brand_links_map):
    by_slug = {}
    for item in items.values():
        by_slug.setdefault(item['brand_slug'], item['brand'])
    for path in ('data/brands.json', 'brands.json'):
        brands = cj.read_json(path, [])
        existing = {cj.slugify(b[0]) for b in brands}
        extra = [[name, brand_links_map[slug]] for slug, name in by_slug.items() if slug not in existing]
        if extra:
            cj.write_json(path, sorted(brands + extra, key=lambda b: b[0].casefold()))


def update_sitemaps(slugs, pages):
    today = cj.TODAY.isoformat()
    files = []
    existing = {loc for path in Path('.').glob('sitemap-beauty-products-*.xml')
                for loc in re.findall(r'<loc>[^<]*/shop/([^<]+)</loc>', path.read_text(encoding='utf-8'))}
    to_index = sorted(set(slugs) - existing)
    for start in range(0, len(to_index), 10000):
        group = to_index[start:start + 10000]
        tag = hashlib.sha256('\n'.join(group).encode()).hexdigest()[:12]
        name = f'sitemap-beauty-products-{tag}.xml'
        files.append(name)
        body = ''.join(f'  <url><loc>{SITE}/shop/{html.escape(s)}</loc><lastmod>{today}</lastmod></url>\n' for s in group)
        Path(name).write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + '</urlset>\n',
                              encoding='utf-8')

    if files:
        index = Path('sitemap-index.xml')
        text = index.read_text(encoding='utf-8')
        add = ''.join(f'  <sitemap><loc>{SITE}/{name}</loc><lastmod>{today}</lastmod></sitemap>\n' for name in files)
        index.write_text(text.replace('</sitemapindex>', add + '</sitemapindex>'), encoding='utf-8')

    shop = Path('sitemap-shop.xml')
    text = shop.read_text(encoding='utf-8')
    add = ''.join(f'  <url><loc>{url}</loc><lastmod>{today}</lastmod><changefreq>weekly</changefreq><priority>0.7</priority></url>\n'
                  for url in pages if f'<loc>{url}</loc>' not in text)
    if add:
        shop.write_text(text.replace('</urlset>', add + '</urlset>'), encoding='utf-8')


def curate(items, drop=DROP_COUNT):
    """Keep the best blend of affordable and well-represented listings; drop the rest."""
    if drop <= 0 or len(items) <= drop:
        return items
    brand_counts = Counter(item['brand_slug'] for item in items.values())
    ranked = brand_counts.most_common()
    brand_rank = {slug: index for index, (slug, _) in enumerate(ranked)}
    brand_span = max(1, len(ranked) - 1)
    prices = sorted(float(item['record'][1]) for item in items.values())
    total = len(prices)

    def price_percentile(price):
        low = bisect.bisect_left(prices, price)
        high = bisect.bisect_right(prices, price)
        return 1 - ((low + high) / 2) / total

    def score(item):
        brand_score = 1 - brand_rank[item['brand_slug']] / brand_span
        return 0.5 * brand_score + 0.5 * price_percentile(float(item['record'][1]))

    ordered = sorted(items.values(), key=lambda item: (-score(item), float(item['record'][1]),
                                                       item['brand_slug'], item['slug']))
    return {item['slug']: item for item in ordered[:len(items) - drop]}


def main(path):
    rows = list(csv.DictReader(open(path, encoding='utf-8-sig')))
    previous = set(MANIFEST.read_text(encoding='utf-8').split()) if MANIFEST.exists() else set()
    items = curate(build_items(rows))
    if not items:
        raise SystemExit('The feed contained no usable products.')
    slugs = sorted(items)
    links = brand_links(items)

    write_products(items, slugs, previous)
    sync_lists(items, slugs, previous)

    brand_names = {item['brand_slug']: item['brand'] for item in items.values()}
    counts, brand_pages = publish_brand_pages(brand_names, items)
    _, type_pages = publish_type_pages(items)
    update_brands_json(items, links)
    cj.update_brand_directory(counts, brand_names)
    update_sitemaps(slugs, brand_pages + type_pages)

    with_category = len({item['type_slug'] for item in items.values()})
    print(f'Beauty: {len(items):,} products; {len(counts):,} brands; {with_category} categories; '
          f'{len(brand_pages):,} new brand pages; {len(type_pages):,} new category pages')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_FEED)
