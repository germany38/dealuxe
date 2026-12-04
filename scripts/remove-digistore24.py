#!/usr/bin/env python3
"""Remove every Digistore24 page now that the affiliate account is deactivated.

Covers the Digistore24 storefront (landing page, brand pages and ~1,500 shop
listings), the homepage/shop promos, every sidebar link and sitemap entry, and
the Journal review pages whose links route through the Digistore24 affiliate id.

Usage: python3 scripts/remove-digistore24.py   (run before update-counts.py)
"""
import glob
import json
import os
import re
import shutil
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

SLUG = 'digistore24'
JOURNAL_MARKERS = ('digistore24', 'checkout-ds24', 'smlux673821')


def rm(path):
    if os.path.isdir(path):
        shutil.rmtree(path)
    elif os.path.exists(path):
        os.remove(path)


def clean_sidebar(pages):
    dg24x = re.compile(r'<!-- dg24x -->.*?<!-- /dg24x -->', re.S)
    link = re.compile(r'<a class="side-link sub " href="/shop/brand/digistore24(?:-exclusives)?/">.*?</a>')
    changed = 0
    for path in pages:
        h = open(path, encoding='utf-8').read()
        new = dg24x.sub('', h)
        new = link.sub('', new)
        if new != h:
            open(path, 'w', encoding='utf-8').write(new)
            changed += 1
    return changed


def main():
    # 1. Storefront pages, data lists and feed sources.
    for path in (f'{SLUG}-exclusives', f'shop/brand/{SLUG}-exclusives', f'shop/brand/{SLUG}'):
        rm(path)
    for path in (f'data/list/brand-{SLUG}-exclusives.json', f'data/list/brand-{SLUG}.json',
                 f'sitemap-shop-products-{SLUG}.xml'):
        rm(path)
    for path in glob.glob(f'data/feeds/{SLUG}-*'):
        rm(path)

    # 2. Shop catalogue: drop Digistore24 listings by name and by affiliate link.
    dg_link = re.compile(r'digistore24|checkout-ds24|smlux673821(?!0a-20)', re.I)
    removed = set()
    for path in glob.glob('data/img/*.json'):
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        trimmed = {}
        for key, record in data.items():
            blob = key + ' ' + ' '.join(str(value) for value in record)
            if key.startswith(SLUG) or dg_link.search(blob):
                removed.add(key)
            else:
                trimmed[key] = record
        if len(trimmed) != len(data):
            Path(path).write_text(json.dumps(trimmed, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    lines = [l for l in Path('data/products.txt').read_text(encoding='utf-8').splitlines()
             if l.strip() and l not in removed]
    Path('data/products.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')

    # Refresh each affected brand list, its landing page count and its sidebar count.
    shop_pages = glob.glob('shop/**/index.html', recursive=True)
    for path in glob.glob('data/list/brand-*.json'):
        slugs = json.loads(Path(path).read_text(encoding='utf-8'))
        kept = [s for s in slugs if s not in removed]
        if kept == slugs:
            continue
        Path(path).write_text(json.dumps(kept, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        brand = Path(path).name[len('brand-'):-len('.json')]
        page = f'shop/brand/{brand}/index.html'
        if os.path.exists(page):
            h = Path(page).read_text(encoding='utf-8')
            h = re.sub(r'<p class="muted">[\d,]+ products?</p>', f'<p class="muted">{len(kept):,} products</p>', h, count=1)
            Path(page).write_text(h, encoding='utf-8')
        link = re.compile(r'(href="/shop/brand/' + re.escape(brand) + r'/"[^>]*>[^<]*<span class="muted">)[\d,]+(</span>)')
        for p in shop_pages:
            h = Path(p).read_text(encoding='utf-8')
            updated = link.sub(lambda m: m.group(1) + f'{len(kept):,}' + m.group(2), h)
            if updated != h:
                Path(p).write_text(updated, encoding='utf-8')

    # 3. Brand registries.
    for path in ('brands.json', 'data/brands.json'):
        entries = json.loads(Path(path).read_text(encoding='utf-8'))
        entries = [e for e in entries if SLUG not in str(e[0]).lower()]
        Path(path).write_text(json.dumps(entries, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')

    # 4. Sidebar links on every shop page.
    changed = clean_sidebar(glob.glob('shop/**/index.html', recursive=True))

    # 5. Homepage and shop promo blocks.
    for path in ('index.html', 'shop/index.html'):
        h = Path(path).read_text(encoding='utf-8')
        h = re.sub(r'\s*<div class="dg24-cta">.*?</div>\s*(?=<(?:section|form)\b)', '\n', h, count=1, flags=re.S)
        Path(path).write_text(h, encoding='utf-8')

    # 6. Sitemaps: drop Digistore24 entries and the dedicated product sitemap.
    url_re = re.compile(r'/shop/([^<" ]+)')
    for path in glob.glob('sitemap*.xml'):
        h = Path(path).read_text(encoding='utf-8')
        kept = []
        for line in h.splitlines():
            if SLUG in line.lower() or 'digistore' in line.lower():
                continue
            match = url_re.search(line)
            if match and match.group(1) in removed:
                continue
            kept.append(line)
        new = '\n'.join(kept) + ('\n' if h.endswith('\n') else '')
        if new != h:
            Path(path).write_text(new, encoding='utf-8')
    legacy = Path('products.txt')
    if legacy.exists():
        kept = [l for l in legacy.read_text(encoding='utf-8', errors='ignore').splitlines()
                if l.strip() and l not in removed and not l.startswith(SLUG)]
        legacy.write_text('\n'.join(kept) + '\n', encoding='utf-8')

    # 7. Journal review pages tied to the Digistore24 account.
    removed = []
    for path in glob.glob('journal/*/index.html'):
        body = open(path, encoding='utf-8').read().lower()
        if any(marker in body for marker in JOURNAL_MARKERS):
            slug = path.split('/')[1]
            shutil.rmtree(f'journal/{slug}')
            removed.append(slug)
    inventory = json.loads(Path('journal.json').read_text(encoding='utf-8'))
    kept = [post for post in inventory if post[0] not in set(removed)]
    for path in ('journal.json', 'data/journal.json'):
        Path(path).write_text(json.dumps(kept, ensure_ascii=False, separators=(',', ':')) + '\n',
                              encoding='utf-8')

    print(f'removed {len(removed)} journal pages; sidebar cleaned on {changed} shop pages')


if __name__ == '__main__':
    main()
