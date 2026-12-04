#!/usr/bin/env python3
"""Publish the new Awin brand catalogue and its Journal articles.

Reads the supplied "shop new products with articles" CSV and:
  * indexes every product in the static catalogue (data/products.txt + data/img
    shards) so it is searchable and gets a server-rendered /shop/<slug> page,
  * builds a /shop/brand/<slug>/ landing page and brand list for each brand,
  * registers the brands in the brand directory,
  * writes one Journal article per brand with a "Visit", "Shop for" and PDF CTA.

Usage: python3 scripts/import-new-shop-brands.py   (run before update-counts.py)
"""
import csv
import glob
import html
import json
import os
import re
import unicodedata
from datetime import date
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

CSV_PATH = '.netlify/assets/6b1228541cfb6117355dd6c1/dealux-shop-new-products-with-articles.csv'
SITE = 'https://dealuxapp.com'
DATE = date.today().isoformat()
SHARDS = 64
BRAND_TEMPLATE = 'shop/brand/shein/index.html'
JOURNAL_TEMPLATE = 'journal/your-first-esim-a-beginner-s-guide-to-prepaid-travel-data/index.html'

# CSV brand -> (slug, display, Journal topic, exclusive PDF category, PDF label, language)
BRANDS = {
    'Bennimarceau.com': ('bennimarceau-com', 'Bennimarceau.com', 'Fashion', 'shoes-bags-and-accessories', 'Shoes & Accessories', 'en'),
    'Decathlon Ireland': ('decathlon-ireland', 'Decathlon Ireland', 'Sports', 'sports-and-outdoors', 'Sports & Outdoors', 'en'),
    'GhostBikes.com': ('ghostbikes-com', 'GhostBikes.com', 'Automotive', 'automotive', 'Automotive', 'en'),
    'Luregod (DE)': ('luregod-de', 'Luregod', 'Fishing', 'sports-and-outdoors', 'Sports & Outdoors', 'de'),
    'SmartBuyGlasses ZA': ('smartbuyglasses-za', 'SmartBuyGlasses', 'Fashion', 'shoes-bags-and-accessories', 'Accessories', 'en'),
    'Viaduct Clothing': ('viaduct-clothing', 'Viaduct Clothing', 'Fashion', 'clothing', 'Clothing', 'en'),
}

csv.field_size_limit(10 ** 8)
e = lambda s: html.escape(s or '', quote=True)


def slugify(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


def shard_of(slug):
    h = 5381
    for c in slug:
        h = ((h * 33) ^ ord(c)) & 0xFFFFFFFF
    return h % SHARDS


def clean_text(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()


def read_json(path, default):
    return json.loads(Path(path).read_text(encoding='utf-8')) if Path(path).exists() else default


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def build_products(rows):
    have = {l for l in Path('data/products.txt').read_text(encoding='utf-8').splitlines() if l}
    shards = {n: read_json(f'data/img/{n}.json', {}) for n in range(SHARDS)}
    by_brand = {c[0]: [] for c in BRANDS.values()}
    for row in rows:
        excel = row['brand']
        cfg = BRANDS.get(excel)
        if not cfg:
            continue
        slug, display = cfg[0], cfg[1]
        base = slugify(f'{slug} {row["name"]}')[:90].strip('-') or f'{slug}-product'
        candidate, n = base, 2
        while candidate in have:
            candidate, n = f'{base}-{n}', n + 1
        have.add(candidate)
        record = [row['name'].strip(), row['price'].strip(), row['currency'].strip(), display,
                  row['image_url'].strip(), row['affiliate_url'].strip(), clean_text(row['description'])[:400]]
        shards[shard_of(candidate)][candidate] = record
        by_brand[slug].append(candidate)

    for n, data in shards.items():
        write_json(f'data/img/{n}.json', data)
    existing = [l for l in Path('data/products.txt').read_text(encoding='utf-8').splitlines() if l]
    new = [s for slugs in by_brand.values() for s in slugs]
    Path('data/products.txt').write_text('\n'.join(new + existing) + '\n', encoding='utf-8')
    for slug, slugs in by_brand.items():
        write_json(f'data/list/brand-{slug}.json', slugs)
    return by_brand


def brand_pages(rows, by_brand):
    template = Path(BRAND_TEMPLATE).read_text(encoding='utf-8')
    first_links = {}
    for row in rows:
        cfg = BRANDS.get(row['brand'])
        if cfg:
            first_links.setdefault(cfg[0], (cfg[1], row['affiliate_url'].strip()))
    for slug, (display, link) in first_links.items():
        n = len(by_brand[slug])
        page = template
        page = re.sub(r'<title>.*?</title>', lambda m: f'<title>{e(display)} — Dealux Shop</title>', page, count=1)
        page = re.sub(r'<meta name="description" content="[^"]*">',
                      f'<meta name="description" content="Shop {n:,} {e(display)} products and deals.">', page, count=1)
        page = re.sub(r'<link rel="canonical" href="[^"]*">',
                      f'<link rel="canonical" href="{SITE}/shop/brand/{slug}/">', page, count=1)
        page = re.sub(r'<h1>Shop .*?</h1>', f'<h1>Shop {e(display)}</h1>', page, count=1)
        page = re.sub(r'<p class="muted">[\d,]+ products?</p>', f'<p class="muted">{n:,} products</p>', page, count=1)
        page = page.replace('data-list="/data/list/brand-shein.json"', f'data-list="/data/list/brand-{slug}.json"')
        Path(f'shop/brand/{slug}').mkdir(parents=True, exist_ok=True)
        Path(f'shop/brand/{slug}/index.html').write_text(page, encoding='utf-8')

    for path in ('brands.json', 'data/brands.json'):
        entries = read_json(path, [])
        known = {slugify(entry[0]) for entry in entries}
        entries.extend([display, link] for slug, (display, link) in first_links.items() if slug not in known)
        entries.sort(key=lambda entry: entry[0].casefold())
        write_json(path, entries)


def sidebar_links():
    block = ('<!-- new-brands -->'
             + ''.join(f'<a class="side-link sub " href="/shop/brand/{cfg[0]}/">{e(cfg[1])}</a>'
                       for cfg in BRANDS.values())
             + '<!-- /new-brands -->')
    marker = re.compile(r'<!-- new-brands -->.*?<!-- /new-brands -->', re.S)
    for path in glob.glob('shop/**/index.html', recursive=True):
        h = Path(path).read_text(encoding='utf-8')
        h = marker.sub('', h)
        if '<!-- pin-brands -->' in h:
            h = h.replace('<!-- pin-brands -->', '<!-- pin-brands -->' + block, 1)
            Path(path).write_text(h, encoding='utf-8')


def journal_articles(rows):
    template = Path(JOURNAL_TEMPLATE).read_text(encoding='utf-8')
    head, rest = template.split('<article class="post">', 1)
    tail = rest.split('</article>', 1)[1]
    articles = {}
    for row in rows:
        cfg = BRANDS.get(row['brand'])
        if not cfg or not (row.get('article_html') or '').strip():
            continue
        slug, display, topic, pdf_cat, pdf_label, lang = cfg
        body = row['article_html'].strip()
        m = re.search(r'<h1[^>]*>(.*?)</h1>', body, re.S)
        title = clean_text(m.group(1)) if m else display
        body = body[m.end():].strip() if m else body
        meta = clean_text(body)[:155].rsplit(' ', 1)[0] + '…'
        art_slug = slugify(title)[:80].strip('-') or slug
        if art_slug in articles:
            continue
        words = len(re.sub(r'<[^>]+>', ' ', body).split())
        affiliate = row['affiliate_url'].strip()
        gold = (f'<a class="btn btn-gold" href="{e(affiliate)}" target="_blank" rel="sponsored nofollow noopener">'
                f'Visit {e(display)} →</a>')
        black = f'<a class="btn btn-dark" href="/shop/brand/{slug}/">Shop for {e(display)} →</a>'
        pdf = f'<a class="btn btn-gold" href="/exclusive/?category={pdf_cat}">Get the {e(pdf_label)} PDF →</a>'
        buttons = gold + black + pdf
        top = f'<!-- dx-cta-top -->\n<div class="dx-brand-cta dx-cta-top">{buttons}</div>\n<!-- /dx-cta-top -->'
        bottom = f'<!-- dx-cta-bottom -->\n<div class="dx-brand-cta dx-cta-bottom">{buttons}</div>\n<!-- /dx-cta-bottom -->'
        canonical = f'{SITE}/journal/{art_slug}/'
        ld = json.dumps({"@context": "https://schema.org", "@type": "Article", "headline": title,
                         "description": meta, "mainEntityOfPage": canonical, "inLanguage": lang,
                         "datePublished": DATE, "dateModified": DATE,
                         "author": {"@type": "Organization", "name": "Dealux"},
                         "publisher": {"@type": "Organization", "name": "Dealux", "url": SITE}},
                        ensure_ascii=False)
        h = head
        h = re.sub(r'<html lang="[^"]*">', f'<html lang="{lang}">', h)
        h = re.sub(r'<title>.*?</title>', lambda m: f'<title>{e(title)} — Dealux Journal</title>', h, flags=re.S)
        h = re.sub(r'(<meta name="description" content=")[^"]*"', lambda m: m[1] + e(meta) + '"', h)
        h = re.sub(r'(<meta (?:property|name)="(?:og|twitter):description" content=")[^"]*"', lambda m: m[1] + e(meta) + '"', h)
        h = re.sub(r'(<meta (?:property|name)="(?:og|twitter):title" content=")[^"]*"', lambda m: m[1] + e(title) + '"', h)
        img = row['image_url'].strip()
        if img:
            if '<meta property="og:image"' in h:
                h = re.sub(r'(<meta property="og:image" content=")[^"]*"', lambda m: m[1] + e(img) + '"', h)
            else:
                h = h.replace('<meta property="og:url"',
                              f'<meta property="og:image" content="{e(img)}">\n<meta property="og:url"', 1)
        h = re.sub(r'<link rel="canonical" href="[^"]*">', lambda m: f'<link rel="canonical" href="{canonical}">', h)
        h = re.sub(r'<meta property="og:url" content="[^"]*">', lambda m: f'<meta property="og:url" content="{canonical}">', h)
        h = re.sub(r'<script type="application/ld\+json">.*?</script>', lambda m: f'<script type="application/ld+json">{ld}</script>',
                   h, count=1, flags=re.S)
        page = (h + '<article class="post">\n  <a class="muted" href="/journal/">← The Journal</a>\n'
                f'  <span class="eyebrow">{e(topic)} · {max(1, round(words / 200))} min read</span>\n'
                f'  <h1>{e(title)}</h1>\n  \n{top}\n'
                '  <div class="post-body"><div class="post-content">\n'
                '<p class="disclosure"><em>Disclosure: Dealux may earn a commission on purchases made through links '
                'on this page, at no extra cost to you.</em></p>\n'
                f'{body}\n{bottom}\n</div></div>\n  \n</article>' + tail)
        out = Path('journal') / art_slug
        out.mkdir(parents=True, exist_ok=True)
        (out / 'index.html').write_text(page, encoding='utf-8')
        articles[art_slug] = (display, topic, row['image_url'].strip())
    return articles


def sitemaps(by_brand, articles):
    all_slugs = [s for slugs in by_brand.values() for s in slugs]
    name = 'sitemap-shop-products-new-brands.xml'
    with open(name, 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for s in all_slugs:
            f.write(f'  <url><loc>{SITE}/shop/{s}</loc><lastmod>{DATE}</lastmod></url>\n')
        f.write('</urlset>\n')
    index = Path('sitemap-index.xml').read_text(encoding='utf-8')
    if name not in index:
        index = index.replace('</sitemapindex>', f'  <sitemap><loc>{SITE}/{name}</loc></sitemap>\n</sitemapindex>')
        Path('sitemap-index.xml').write_text(index, encoding='utf-8')

    shop = Path('sitemap-shop.xml').read_text(encoding='utf-8')
    urls = ''.join(f'  <url><loc>{SITE}/shop/brand/{slug}/</loc><lastmod>{DATE}</lastmod></url>\n' for slug in by_brand)
    if urls:
        shop = shop.replace('</urlset>', urls + '</urlset>')
        Path('sitemap-shop.xml').write_text(shop, encoding='utf-8')


def main():
    rows = list(csv.DictReader(open(CSV_PATH, encoding='utf-8-sig')))
    by_brand = build_products(rows)
    brand_pages(rows, by_brand)
    sidebar_links()
    articles = journal_articles(rows)
    sitemaps(by_brand, articles)
    # Drop the legacy duplicate catalogue's Digistore24 lines as well.
    legacy = Path('products.txt')
    if legacy.exists():
        kept = [l for l in legacy.read_text(encoding='utf-8', errors='ignore').splitlines() if 'digistore' not in l.lower()]
        legacy.write_text('\n'.join(kept) + '\n', encoding='utf-8')
    print(f'{sum(len(v) for v in by_brand.values()):,} products, {len(by_brand)} brands, {len(articles)} articles')


if __name__ == '__main__':
    main()
