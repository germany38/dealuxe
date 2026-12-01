#!/usr/bin/env python3
"""Publish an Awin "retail" product feed into the shop catalog.

Usage: python3 scripts/import-awin-retail.py data/feeds/awin-retail-en_US.csv[.gz]

Awin's retail export uses different columns from the standard download (title,
price "39.99 USD", brand, advertiser_id/advertiser_name, image_link,
availability, condition, google_product_category) and carries the click
tracking in an awin1.com/cread.php link. Each row is normalised onto the export
format and published through import-awin-export.py, so it lands in the Netlify
Database migration, the static product shards, the brand/department/type lists,
the brand pages and the sitemaps. Product names, prices and the tracking links
are preserved exactly. Departments and types are inferred from the title with a
small keyword ruleset, since the retail feed ships no category.

Rows classed as clear adult / intimate apparel (lingerie, nightwear, hosiery,
"sexy" pieces) are dropped before publishing.
"""
import csv
import gzip
import importlib.util
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


def _load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f'{name}.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


export = _load('import-awin-export')
awin, cj = export.awin, export.cj

# Clear adult / sexual or intimate items: lingerie, nightwear, hosiery and
# otherwise suggestive pieces. General gothic/renaissance costume wear, corsets
# and bustiers are intentionally kept. Matched against the product title.
EXCLUDE = re.compile(
    r'\bsexy\b|night\s*gown|nightgown|sleepwear|negligee|chemise|paja?mas?\b|babydoll|'
    r'\bbra\b|bralette|lingerie|underwear|panties|\bthong\b|g-?string|crotchless|pasties|'
    r'garter|stockings?\b',
    re.I,
)

# (pattern, Awin category) searched in the title; first match wins. Every target
# category already exists in the shop tree (awin.CATEGORY).
RULES = [
    (r'costume|cosplay|character|outfit|fairy wings|fairy ears|elf ears', 'Fancy Dress'),
    (r'gift card|mystery box|mystery bag', 'Gifts'),
    (r'\bdress\b|\bgown\b|sundress|overdress|petticoat|jumpsuit', "Women's Dresses & Skirts"),
    (r'\bskirt\b', "Women's Dresses & Skirts"),
    (r'coat|jacket|overcoat|parka|cloak|cape|cardigan|shawl|wrap top|\bwrap\b', "Women's Outerwear"),
    (r'corset|bustier|bodice|cincher|waist ?belt|waistband|corselet', "Women's Tops"),
    (r'\btop\b|\btops\b|blouse|shirt|cami|vest|pullover|sweater|tunic|jumper|t-shirt|tees?\b', "Women's Tops"),
    (r'trouser|pants|bloomers|leggings|palazzo|breeches|shorts', "Women's Trousers"),
    (r'boots?|shoes?|sandals?|heels?|slippers?|footwear', 'Shoes'),
    (r'\bbags?\b|backpack|tote|pouch|wallet|purse|clutch|luggage|satchel', 'Bags'),
    (r'necklace|earrings?|ear ?cuffs?|ear ?clips?|bracelet|ring\b|\brings\b|brooch|pendant|crown|tiara|jewell?ery|hair ?comb|hairpin',
     "Women's Jewellery"),
    (r'swimsuit|swimwear|bikini|beach', "Women's Swimwear"),
    (r'\bbelts?\b|waist ?chain|body ?chain|choker|gloves?|\bhat\b|\bhats\b|headpiece|headband|hair ?stick|'
     r'\bveil\b|\bfan\b|eyepatch|bandana|\bscarf\b|\bturban\b|dreadlocks', 'Accessories'),
    (r'socks|hosiery|\btights\b|arm ?warmers', 'General Clothing'),
]
RULES = [(re.compile(pattern, re.I), category) for pattern, category in RULES]
DEFAULT_CATEGORY = 'General Clothing'

PRICE_RE = re.compile(r'^(\d+(?:\.\d+)?)\s+([A-Z]{3})$')


def resolve_category(title):
    for pattern, category in RULES:
        if pattern.search(title):
            return category
    return DEFAULT_CATEGORY


def open_feed(path):
    path = Path(path)
    if path.suffix == '.gz' or str(path).endswith('.gz'):
        return gzip.open(path, 'rt', encoding='utf-8-sig', newline='')
    return path.open(encoding='utf-8-sig', newline='')


def read_feed(path, known):
    items = {}
    skipped = []
    with open_feed(path) as stream:
        for row in csv.DictReader(stream):
            if None in row or None in row.values():
                raise ValueError(f"Malformed row for product {row.get('id')}")
            merchant, product = row['advertiser_id'].strip(), row['id'].strip()
            if not re.fullmatch(r'\d+-\d+', f'{merchant}-{product}'):
                raise ValueError(f'Invalid merchant/product id for product {product}')
            url = urlparse(row['aw_deep_link'].strip())
            query = parse_qs(url.query)
            if (url.scheme != 'https' or url.netloc != 'www.awin1.com'
                    or query.get('awinmid') != [merchant] or not query.get('ued')):
                raise ValueError(f'Invalid affiliate link for product {product}')
            if urlparse(unquote(query['ued'][0])).netloc != 'scarletdarkness.com':
                raise ValueError(f'Unexpected destination for product {product}')

            name = cj.clean_text(row['title'])
            if EXCLUDE.search(name):
                skipped.append(name)
                continue

            match = PRICE_RE.match(row['price'].strip())
            if not match:
                raise ValueError(f'Invalid price for product {product}: {row["price"]!r}')
            price, currency = match.group(1), match.group(2)

            brand = cj.clean_text(row['brand']) or cj.clean_text(row['advertiser_name'])
            slug = known.get((merchant, product)) or (
                f'awin-{cj.slugify(brand)}-{cj.slugify(name)[:90].strip("-")}-{merchant}-{product}')
            image = row['image_link'].strip() if urlparse(row['image_link'].strip()).scheme == 'https' else ''
            description = cj.clean_text(row['description'])
            category = resolve_category(name)
            dept, kind = awin.CATEGORY[category]
            availability = (row['availability'] or 'in_stock').strip()

            raw = {
                'product_name': name, 'search_price': price, 'currency': currency,
                'merchant_name': row['advertiser_name'], 'category_name': category,
                'aw_deep_link': row['aw_deep_link'].strip(), 'description': description[:500],
                'aw_product_id': product, 'merchant_id': merchant, 'brand_name': brand,
                'colour': row['color'].strip(), 'condition': row['condition'].strip(),
                'stock_status': availability, 'google_product_category': row['google_product_category'].strip(),
            }
            details = {
                'merchant': row['advertiser_name'], 'category': category, 'type_slug': kind,
                'brand_slug': cj.slugify(brand), 'product_brand': brand,
                'stock_status': availability, 'condition': row['condition'].strip(),
            }
            for source, key in (('color', 'colour'), ('gtin', 'ean')):
                if row.get(source, '').strip():
                    details[key] = row[source].strip()
            if row.get('google_product_category', '').strip():
                details['product_type'] = row['google_product_category'].strip()
            if availability == 'in_stock':
                details['power_deal'] = f'Trending best seller in {kind} with in-stock availability.'

            record = [name, price, currency, brand, image, row['aw_deep_link'].strip(), description, details]
            if slug in items:
                raise ValueError(f'Duplicate feed row for product {product}')
            items[slug] = (slug, raw, record, dept, kind)
    if not items:
        raise ValueError('The feed contained no products')
    if skipped:
        print(f'Skipped {len(skipped)} rows classed as adult/intimate apparel:')
        for title in sorted(set(skipped)):
            print(f'  - {title}')
    return items


if __name__ == '__main__':
    export.read_feed = read_feed
    export.main(Path(sys.argv[1]).resolve())
