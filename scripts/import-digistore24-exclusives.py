#!/usr/bin/env python3
"""Build the indexable /shop/brand/digistore24-exclusives/ store directory.

Sources (kept under data/feeds/ so the build is reproducible offline):
  data/feeds/digistore24-pins.json     pins for the SMlux673821 "digistore-must-haves"
                                       and "ebooks" Pinterest boards
  data/feeds/digistore24-products.csv  the published Google Sheet of Digistore24 products

Every product is de-duplicated by its Digistore24 product id (or host + path when there is
none), each destination link is HTTP-checked, and anything that does not respond is dropped.
The survivors become Shop listings under a new "Digistore24 Exclusives" brand with its own
brand page, sidebar link and sitemap. Re-running is idempotent.

Usage: python3 scripts/import-digistore24-exclusives.py [--recheck]
"""
import csv
import glob
import html
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

SITE = 'https://dealuxapp.com'
DATE = '2026-12-02'
BRAND = 'Digistore24 Exclusives'
SLUG = 'digistore24-exclusives'
TOP = 'digistore24-exclusives'  # top-level landing page path
SHARDS = 64
PINS = 'data/feeds/digistore24-pins.json'
SHEET = 'data/feeds/digistore24-products.csv'
STATUS = 'data/feeds/digistore24-link-status.json'
TEMPLATE = 'shop/brand/amazon-exclusives/index.html'
ARTICLE = 'digistore24-review-why-this-platform-marketplace-is-worth-getting-into-today'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'


def slugify(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


def shard_of(slug):
    h = 5381
    for c in slug:
        h = ((h * 33) ^ ord(c)) & 0xFFFFFFFF
    return h % SHARDS


def read(path, default):
    return json.loads(open(path, encoding='utf-8').read()) if os.path.exists(path) else default


def write(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(json.dumps(data, ensure_ascii=False, separators=(',', ':')))


def pin_title(desc):
    d = re.sub(r'#\w+', '', desc)
    d = re.sub(r'[\U0001F000-\U0001FAFF☀-➿️]', '', d).strip()
    first = re.split(r'(?<=[.!?])\s|\n|—| - ', d, maxsplit=1)[0].strip(' .,:;')
    if len(first) > 90:
        first = first[:90].rsplit(' ', 1)[0]
    return first or 'Featured find'


def pin_image(pin):
    imgs = pin.get('images') or {}
    for key in ('564x', 'originals', '236x'):
        if imgs.get(key, {}).get('url'):
            return imgs[key]['url']
    return ''


def dedupe_key(url):
    u = html.unescape(url).strip()
    parts = urlsplit(u)
    host = parts.netloc.lower()
    m = re.search(r'/(?:product|redir)/(\d+)', parts.path)
    if m and ('ds24' in host or 'digistore24' in host):
        return 'ds24:' + m.group(1)
    return host + re.sub(r'/+$', '', parts.path).lower()


def collect():
    """Merge the Pinterest boards and the spreadsheet into one record per product."""
    items, order = {}, []
    boards = read(PINS, {})
    for board, pins in boards.items():
        for pin in pins:
            link = html.unescape(pin.get('link') or '').strip()
            if not link:
                continue
            desc = re.sub(r'\s+', ' ', html.unescape(pin.get('description') or '')).strip()
            key = dedupe_key(link)
            if key not in items:
                items[key] = {'title': pin_title(desc), 'image': pin_image(pin), 'desc': desc,
                              'link': link, 'board': board, 'sheet': False}
                order.append(key)
            else:
                it = items[key]
                if not it['image']:
                    it['image'] = pin_image(pin)
                if not it['desc']:
                    it['desc'] = desc
    for row in csv.DictReader(open(SHEET, encoding='utf-8-sig')):
        link = html.unescape(row.get('affiliate_url') or '').strip()
        name = re.sub(r'\s+', ' ', html.unescape(row.get('Product name') or '')).strip()
        if not link or not name:
            continue
        key = dedupe_key(link)
        if key not in items:
            items[key] = {'title': name, 'image': '', 'desc': '', 'link': link, 'board': 'sheet', 'sheet': True}
            order.append(key)
        else:
            items[key]['sheet'] = True
            items[key]['title'] = name  # the spreadsheet name is the official product name
    return items, order


ALIVE = {'200', '201', '202', '203', '204', '205', '206', '301', '302', '303',
         '307', '308', '401', '403', '405', '406', '408', '429'}


def probe(url):
    """Return the raw HTTP status of a link without following redirects.

    curl is preferred because some affiliate servers drop Python's TLS handshake;
    urllib is a fallback when curl is unavailable.
    """
    if shutil.which('curl'):
        try:
            out = subprocess.run(['curl', '-sS', '-o', os.devnull, '-w', '%{http_code}',
                                  '--max-time', '30', '-A', UA, url],
                                 capture_output=True, text=True, timeout=45)
            return out.stdout.strip() or '000'
        except Exception:
            return '000'
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=25) as r:
            return str(r.status)
    except urllib.error.HTTPError as e:
        return str(e.code)
    except Exception:
        return '000'


def check(url, cache, recheck):
    if not recheck and url in cache:
        return cache[url]
    alive = probe(url) in ALIVE
    cache[url] = alive
    return alive


def main():
    recheck = '--recheck' in sys.argv
    items, order = collect()
    cache = read(STATUS, {})
    urls = sorted({items[k]['link'] for k in order})
    todo = [u for u in urls if recheck or u not in cache]
    if todo:
        print(f'checking {len(todo)} links…')
        with ThreadPoolExecutor(max_workers=32) as pool:
            futures = {pool.submit(check, u, cache, recheck): u for u in todo}
            for i, _ in enumerate(as_completed(futures), 1):
                if i % 200 == 0:
                    print(f'  {i}/{len(todo)}')
        write(STATUS, cache)
    alive = [k for k in order if cache.get(items[k]['link'])]
    dropped = len(order) - len(alive)
    print(f'{len(order)} unique products, {len(alive)} live, {dropped} dropped as broken')

    # Products with a photo first so the storefront opens on the curated pins, then the rest.
    alive.sort(key=lambda k: (0 if items[k]['image'] else 1, order.index(k)))

    shards = {n: read(f'data/img/{n}.json', {}) for n in range(SHARDS)}
    # Drop any listings from a previous run so re-running stays idempotent.
    for data in shards.values():
        for s in [key for key, rec in data.items() if len(rec) > 3 and rec[3] == BRAND]:
            del data[s]
    old = [line.strip() for line in open('data/products.txt', encoding='utf-8') if line.strip()]
    old = [s for s in old if not s.startswith(SLUG + '-')]
    have = set(old)
    slugs = []
    for k in alive:
        it = items[k]
        base = slugify(f'{BRAND} {it["title"]}')[:80].strip('-') or f'{SLUG}-product'
        slug, n = base, 2
        while slug in have:
            slug, n = f'{base}-{n}', n + 1
        have.add(slug)
        price = ''
        rec = [it['title'], price, 'USD', BRAND, it['image'], it['link'], it['desc'][:400]]
        shards[shard_of(slug)][slug] = rec
        slugs.append(slug)
    for n, data in shards.items():
        write(f'data/img/{n}.json', data)
    with open('data/products.txt', 'w', encoding='utf-8') as f:
        f.write('\n'.join(old + slugs) + '\n')
    write(f'data/list/brand-{SLUG}.json', slugs)

    build_page(len(slugs))
    sidebar(len(slugs))
    build_toplevel(len(slugs))
    brands(items[alive[0]]['link'] if alive else f'{SITE}/shop/brand/{SLUG}/')
    sitemaps(slugs)
    pages_sitemap()
    print(f'{len(slugs)} products published to /shop/brand/{SLUG}/ and /{TOP}/')


def build_page(n):
    page = open(TEMPLATE, encoding='utf-8').read()
    # Only rewrite the page's own identity; the shared sidebar cross-links must stay as they are.
    page = page.replace(f'{SITE}/shop/brand/amazon-exclusives/', f'{SITE}/shop/brand/{SLUG}/')
    page = page.replace('data-list="/data/list/brand-amazon-exclusives.json"',
                        f'data-list="/data/list/brand-{SLUG}.json"')
    page = page.replace('<title>Amazon Exclusives — Dealux Shop</title>', f'<title>{BRAND} — Dealux Shop</title>')
    page = page.replace('<h1>Shop Amazon Exclusives</h1>', f'<h1>Shop {BRAND}</h1>')
    page = re.sub(r'<meta name="description" content="[^"]*">',
                  f'<meta name="description" content="Browse {n:,} Digistore24 Exclusives: hand-picked '
                  f'digital products, ebooks, courses and software from the Digistore24 marketplace.">', page, count=1)
    page = re.sub(r'<p class="muted">\d+ products · hand-picked [^<]*<a href="/shop/brand/amazon/">Amazon</a> range too\.</p>',
                  f'<p class="muted">{n:,} hand-picked digital products from the Digistore24 marketplace. '
                  f'<a href="/{TOP}/">Browse the full Digistore24 store →</a> · '
                  f'<a href="/journal/{ARTICLE}/">Read our Digistore24 review →</a></p>', page)
    os.makedirs(f'shop/brand/{SLUG}', exist_ok=True)
    open(f'shop/brand/{SLUG}/index.html', 'w', encoding='utf-8').write(page)


def build_toplevel(n):
    """A top-level landing page with the full Shop sidebar, built from the brand page."""
    page = open(f'shop/brand/{SLUG}/index.html', encoding='utf-8').read()
    page = page.replace(f'{SITE}/shop/brand/{SLUG}/', f'{SITE}/{TOP}/')
    page = re.sub(r'<title>.*?</title>', f'<title>{BRAND} — {n:,} Digital Products | Dealux</title>', page, count=1)
    page = re.sub(r'<meta name="description" content="[^"]*">',
                  f'<meta name="description" content="All {n:,} hand-picked Digistore24 products in one place — '
                  f'ebooks, courses, software and tools from the Digistore24 marketplace.">', page, count=1)
    page = page.replace(f'<h1>Shop {BRAND}</h1>', f'<h1>{BRAND}</h1>')
    page = re.sub(r'<p class="muted">[\d,]+ hand-picked digital products from the Digistore24 marketplace\..*?</p>',
                  f'<p class="muted">All {n:,} hand-picked Digistore24 products in one place — the full collection, '
                  f'ready to browse. <a href="/shop/brand/{SLUG}/">See the same range in the Shop →</a> · '
                  f'<a href="/journal/{ARTICLE}/">Read our Digistore24 review →</a></p>', page, count=1, flags=re.S)
    os.makedirs(TOP, exist_ok=True)
    open(f'{TOP}/index.html', 'w', encoding='utf-8').write(page)


def pages_sitemap():
    url = f'{SITE}/{TOP}/'
    sm = open('sitemap-pages.xml', encoding='utf-8').read()
    if f'<loc>{url}</loc>' not in sm:
        sm = sm.replace('</urlset>', f'  <url><loc>{url}</loc><lastmod>{DATE}</lastmod>'
                                    f'<changefreq>weekly</changefreq><priority>0.9</priority></url>\n</urlset>')
        open('sitemap-pages.xml', 'w', encoding='utf-8').write(sm)
    idx = open('sitemap-index.xml', encoding='utf-8').read()
    idx = re.sub(r'(<loc>[^<]*/sitemap-pages\.xml</loc><lastmod>)[^<]*', lambda m: m.group(1) + DATE, idx)
    open('sitemap-index.xml', 'w', encoding='utf-8').write(idx)


def sidebar(n):
    link = f'<a class="side-link sub " href="/shop/brand/{SLUG}/">{BRAND} <span class="muted">{n:,}</span></a>'
    block = f'<!-- dg24x -->{link}<!-- /dg24x -->'
    for path in glob.glob('shop/**/index.html', recursive=True):
        h = open(path, encoding='utf-8').read()
        strip = re.sub(r'<!-- dg24x -->.*?<!-- /dg24x -->', '', h, flags=re.S)
        if '<!-- pin-brands -->' in strip:
            updated = strip.replace('<!-- pin-brands -->', block + '<!-- pin-brands -->', 1)
        else:
            marker = '<summary><span class="side-link side-heading">Shop by brand</span></summary>\n    '
            updated = strip.replace(marker, marker + block, 1) if marker in strip else strip
        if updated != h:
            open(path, 'w', encoding='utf-8').write(updated)


def brands(link):
    for path in ('data/brands.json', 'brands.json'):
        entries = read(path, [])
        if not any(e[0] == BRAND for e in entries):
            entries.append([BRAND, link])
            entries.sort(key=lambda e: e[0].casefold())
            write(path, entries)


def sitemaps(slugs):
    url = f'{SITE}/shop/brand/{SLUG}/'
    sm = open('sitemap-shop.xml', encoding='utf-8').read()
    if f'<loc>{url}</loc>' not in sm:
        sm = sm.replace('</urlset>', f'  <url><loc>{url}</loc><lastmod>{DATE}</lastmod></url>\n</urlset>')
        open('sitemap-shop.xml', 'w', encoding='utf-8').write(sm)
    name = 'sitemap-shop-products-digistore24.xml'
    with open(name, 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for s in slugs:
            f.write(f'  <url><loc>{SITE}/shop/{s}</loc><lastmod>{DATE}</lastmod></url>\n')
        f.write('</urlset>\n')
    index = open('sitemap-index.xml', encoding='utf-8').read()
    if name not in index:
        index = index.replace('</sitemapindex>',
                              f'  <sitemap><loc>{SITE}/{name}</loc><lastmod>{DATE}</lastmod></sitemap>\n</sitemapindex>')
        open('sitemap-index.xml', 'w', encoding='utf-8').write(index)


if __name__ == '__main__':
    main()
