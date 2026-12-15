#!/usr/bin/env python3
"""Link every brand's Journal article into the shop, above its affiliate link.

Usage: python3 scripts/shop_brand_ctas.py   (rebuilds data/brand-shop.json)

This is the data side of the reusable import pathway:

1. Every journal article that points at a shop brand page through its
   "Shop for <brand>" call to action is mapped back to that brand, so the shop
   can link to the brand's own buying guide.
2. Each brand's product catalog is tallied by department to find the most
   applicable Exclusive PDF category for /exclusive/?category=... links, and a
   merchant-level affiliate outbound link is derived from the brand's feed.
3. The mapping ships as data/brand-shop.json and app.js renders it at runtime:
   brand landing pages get the Journal guide on top of the brand's own
   affiliate outbound link and the Exclusive PDF link, and product pages get
   the same stack on top of the buy button. No static pages are rewritten, so
   imports stay small.
"""
import glob
import html
import importlib.util
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

spec = importlib.util.spec_from_file_location('cj', os.path.join(os.path.dirname(__file__), 'import-cj-links.py'))
cj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cj)
spec = importlib.util.spec_from_file_location('awin', Path(__file__).with_name('import-awin.py'))
awin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(awin)

MAP_PATH = Path('data/brand-shop.json')

# Shop department -> (Exclusive category slug, short label). Falls back to the
# ever-populated Deals & Smart Shopping category so a button never lands on an
# empty shelf.
DEPT_EXCLUSIVE = {
    'home-decor': ('home-decor', 'Home'),
    'living-room': ('living-room', 'Living Room'),
    'bedroom': ('bedroom', 'Bedroom'),
    'dining': ('dining', 'Dining'),
    'accent-furniture': ('home-decor', 'Home'),
    'outdoor': ('outdoor-and-garden', 'Outdoor'),
    'home-garden': ('outdoor-and-garden', 'Outdoor'),
    'office': ('home-office', 'Office'),
    'electronics': ('electronics', 'Tech'),
    'wellness': ('wellness-and-massage', 'Wellness'),
    'jewelry': ('jewelry', 'Jewelry'),
    'clothing': ('clothing', 'Fashion'),
    'hair-beauty': ('hair-and-beauty', 'Beauty'),
    'education': ('education-and-classroom', 'Education'),
    'fan-shop': ('sports-fan-shop', 'Fan Shop'),
    'cameras-photo': ('cameras-and-photo', 'Photography'),
    'travel': ('travel-and-connectivity', 'Travel'),
    'food-snacks': ('food-and-snacks', 'Food'),
    'shoes-bags': ('shoes-bags-and-accessories', 'Accessories'),
    'toys-hobbies': ('toys-costumes-and-pets', 'Pets & Toys'),
    'sports-outdoors': ('sports-and-outdoors', 'Sports'),
    'experiences': ('tickets-and-experiences', 'Experiences'),
    'precious-metals': ('coins-and-precious-metals', 'Coins'),
    'automotive': ('automotive', 'Automotive'),
    'services': ('deals-and-smart-shopping', 'Deals'),
}
PDF_FALLBACK = ('deals-and-smart-shopping', 'Deals')


def article_title(text, art):
    match = re.search(r'<h1[^>]*>(.*?)</h1>', text, re.S)
    if not match:
        return art.replace('-', ' ').title()
    return html.unescape(re.sub(r'<[^>]+>', ' ', match.group(1))).strip()


def scan_journal():
    """brand slug -> (article slug, title) for every article whose call to
    action links into that brand's shop directory."""
    best = {}
    for path in sorted(glob.glob('journal/*/index.html')):
        art = path.split(os.sep)[1]
        try:
            text = Path(path).read_text(encoding='utf-8')
        except OSError:
            continue
        title = article_title(text, art)
        for bslug in sorted(set(re.findall(r'href="/shop/brand/([^/"/]+)/"', text))):
            prev = best.get(bslug)
            if prev is None or (art.startswith(bslug) and not prev[0].startswith(bslug)):
                best[bslug] = (art, title)
    return best


def record_dept(record):
    """Shop department for a product record, when the feed carried one."""
    details = record[7] if len(record) > 7 and isinstance(record[7], dict) else {}
    dept = details.get('dept')
    if dept:
        return dept
    category = details.get('category') or ''
    return awin.CATEGORY.get(category, (None, None))[0] or ''


def outbound_link(link):
    """A merchant-level affiliate link: Awin pclick deep links point at a single
    product, so generify them to the merchant's cread link."""
    try:
        url = urlparse(link or '')
        query = parse_qs(url.query)
    except ValueError:
        return link or ''
    if url.scheme == 'https' and url.netloc == 'www.awin1.com' and 'pclick.php' in url.path:
        mid, aff = query.get('m', [''])[0], query.get('a', [''])[0]
        if mid and aff:
            return f'https://www.awin1.com/cread.php?awinmid={mid}&awinaffid={aff}'
    return link or ''


def build_map():
    """Write data/brand-shop.json:
    {brand slug: [journal slug, pdf category, pdf label, outbound link]}."""
    journal = scan_journal()
    tally = {}
    outbound = {}
    for pattern in ('data/awin2/*.json', 'data/awin/*.json', 'data/img/*.json'):
        for path in glob.glob(pattern):
            try:
                shard = json.loads(Path(path).read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            for record in shard.values():
                if len(record) < 6 or not record[3]:
                    continue
                bslug = cj.slugify(record[3])
                if not bslug:
                    continue
                outbound.setdefault(bslug, record[5] or '')
                dept = record_dept(record)
                if dept:
                    tally.setdefault(bslug, Counter())[dept] += 1
    out = {}
    for bslug in sorted(set(journal) | set(tally)):
        entry = journal.get(bslug, ('',))
        dept = tally[bslug].most_common(1)[0][0] if bslug in tally else ''
        cat, label = DEPT_EXCLUSIVE.get(dept, PDF_FALLBACK)
        out[bslug] = [entry[0], cat, label, outbound_link(outbound.get(bslug, ''))]
    MAP_PATH.parent.mkdir(exist_ok=True)
    cj.write_json(str(MAP_PATH), out)
    return out


def main(brand_args=None):
    mapping = build_map()
    articles = sum(1 for entry in mapping.values() if entry[0])
    print(f'brand-shop map: {len(mapping):,} brands; {articles:,} with a Journal article')


if __name__ == '__main__':
    main(sys.argv[1:])
