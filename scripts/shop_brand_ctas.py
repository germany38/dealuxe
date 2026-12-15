#!/usr/bin/env python3
"""Link every brand's Journal article into the shop, above its affiliate link.

Usage: python3 scripts/shop_brand_ctas.py [brand-slug ...]   (no args = every brand)

This is the reusable pathway behind brand imports:

1. Every journal article that points at a shop brand page through its
   "Shop for <brand>" call to action is mapped back to that brand, so the shop
   can link to the brand's own buying guide.
2. Each brand's product catalog is tallied by department to find the most
   applicable Exclusive PDF category for /exclusive/?category=... links.
3. The mapping ships as data/brand-shop.json for the client-side product pages
   (app.js renders the guide link on top of the brand's affiliate buy button,
   with the PDF button underneath).
4. Static /shop/brand/<slug>/ landing pages get the same call-to-action stack:
   the Journal guide on top, then the brand's own affiliate outbound link and
   the Exclusive PDF link.

Re-running is a no-op: the inserted markup sits between dx-shop-cta markers.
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
BRAND_PAGE_RE = re.compile(r'<p class="muted">[\d,]+ products?</p>')
CTA_RE = re.compile(r'\n?[ \t]*<!-- dx-shop-cta -->.*?<!-- /dx-shop-cta -->[ \t]*\n?[ \t]*', re.S)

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


def brand_departments():
    """brand slug -> Counter of departments across its published products."""
    tally = {}
    for pattern in ('data/img/*.json', 'data/awin/*.json'):
        for path in glob.glob(pattern):
            try:
                shard = json.loads(Path(path).read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            for record in shard.values():
                if len(record) < 4 or not record[3]:
                    continue
                bslug = cj.slugify(record[3])
                if not bslug:
                    continue
                dept = record_dept(record)
                if dept:
                    tally.setdefault(bslug, Counter())[dept] += 1
    return tally


def build_map():
    """Write data/brand-shop.json: {brand slug: [journal slug, pdf cat, pdf label]}."""
    journal = scan_journal()
    tally = brand_departments()
    out = {}
    for bslug in sorted(set(journal) | set(tally)):
        entry = journal.get(bslug, ('',))
        dept = tally[bslug].most_common(1)[0][0] if bslug in tally else ''
        cat, label = DEPT_EXCLUSIVE.get(dept, PDF_FALLBACK)
        out[bslug] = [entry[0], cat, label]
    MAP_PATH.parent.mkdir(exist_ok=True)
    cj.write_json(str(MAP_PATH), out)
    return out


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


def cta_html(bslug, entry, brand_name, brand_link):
    name = html.escape(brand_name, quote=True)
    buttons = ''
    if entry[0]:
        buttons += (f'<a class="btn btn-dark" href="/journal/{html.escape(entry[0], quote=True)}/">'
                    f'Read our {name} guide →</a>')
    if brand_link:
        buttons += (f'<a class="btn btn-gold" href="{html.escape(brand_link, quote=True)}" target="_blank" '
                    f'rel="sponsored nofollow noopener">Visit {name} →</a>')
    if entry[1]:
        buttons += (f'<a class="btn btn-gold" href="/exclusive/?category={html.escape(entry[1], quote=True)}">'
                    f'Get the {html.escape(entry[2])} PDF →</a>')
    if not buttons:
        return ''
    return (f'<!-- dx-shop-cta -->\n<div class="dx-brand-cta dx-cta-top">{buttons}</div>\n'
            f'<!-- /dx-shop-cta -->')


def apply_brand_page(bslug, entry, brand_name, brand_link):
    path = Path(f'shop/brand/{bslug}/index.html')
    if not path.exists():
        return False
    page = path.read_text(encoding='utf-8')
    original = page
    block = cta_html(bslug, entry, brand_name, brand_link)
    if CTA_RE.search(page):
        # Refresh the managed block in place, normalizing surrounding whitespace.
        if block:
            page = CTA_RE.sub(lambda m: '\n    ' + block + '\n    ', page, count=1)
        else:
            page = CTA_RE.sub('\n    ', page, count=1)
    elif block and '<div class="dx-brand-cta' not in page:
        # A page that already carries its own call-to-action stack keeps it.
        match = BRAND_PAGE_RE.search(page)
        if not match:
            return False
        page = page[:match.end()] + '\n    ' + block + '\n    ' + page[match.end():]
    if page == original:
        return False
    path.write_text(page, encoding='utf-8')
    return True


def brand_names(slugs):
    names = {}
    for name, link in cj.read_json('brands.json', []):
        names.setdefault(cj.slugify(name), (name, link))
    for slug in slugs:
        if slug in names:
            continue
        page = Path(f'shop/brand/{slug}/index.html')
        if page.exists():
            match = re.search(r'<h1>Shop (.*?)</h1>', page.read_text(encoding='utf-8'))
            if match:
                names[slug] = (html.unescape(match.group(1)), '')
        names.setdefault(slug, (slug.replace('-', ' ').title(), ''))
    return names


def main(brand_args):
    mapping = build_map()
    slugs = brand_args or sorted({Path(p).parent.name for p in glob.glob('shop/brand/*/index.html')})
    names = brand_names(slugs)
    changed = 0
    for bslug in slugs:
        name, link = names.get(bslug, (bslug.replace('-', ' ').title(), ''))
        entry = mapping.get(bslug, ['', PDF_FALLBACK[0], PDF_FALLBACK[1]])
        changed += apply_brand_page(bslug, entry, name, outbound_link(link))
    print(f'brand-shop map: {len(mapping):,} brands; CTA applied to {changed:,} of {len(slugs):,} brand pages')


if __name__ == '__main__':
    main(sys.argv[1:])
