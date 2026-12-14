#!/usr/bin/env python3
"""Publish the Carson Dellosa catalog CSV into the shop, brand directory and Journal.

Usage: python3 scripts/import-carson-dellosa.py <catalog.csv>   (run before update-counts.py)

Every row becomes a searchable /shop/<slug> product, its brand gets a
/shop/brand/<slug>/ landing page registered in the brand directory, and the
row's buying guide is published as an indexable Journal article. Catalog rows
are also seeded into Netlify Database through an immutable migration. Re-running
is idempotent.
"""
import csv
import datetime
import glob
import hashlib
import html
import importlib.util
import json
import os
import re
import sys
import unicodedata
from decimal import Decimal
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

csv.field_size_limit(10 ** 8)
TODAY = datetime.date.today().isoformat()
SHARDS = 64
MERCHANT = 'Carson Dellosa Education'
BRAND_TEMPLATE = 'shop/brand/3w/index.html'
JOURNAL_TEMPLATE = 'journal/your-first-esim-a-beginner-s-guide-to-prepaid-travel-data/index.html'

CATEGORY_TYPES = {
    'Mathematics': ('education', 'workbooks'),
    'Reading and comprehension': ('education', 'workbooks'),
    'General learning resources': ('education', 'workbooks'),
    'Writing and grammar': ('education', 'workbooks'),
    'Science and engineering': ('education', 'workbooks'),
    'Social studies and geography': ('education', 'workbooks'),
    'Phonics and spelling': ('education', 'workbooks'),
    'Early learning': ('education', 'workbooks'),
    'Assessment and review': ('education', 'workbooks'),
    'Homeschool and multi-subject learning': ('education', 'workbooks'),
    'World languages': ('education', 'workbooks'),
    'Critical thinking and enrichment': ('education', 'workbooks'),
    'Faith-based learning': ('education', 'workbooks'),
    'Classroom borders': ('education', 'classroom-decor'),
    'Classroom displays': ('education', 'classroom-decor'),
    'Learning games and manipulatives': ('education', 'learning-games'),
    'Classroom supplies': ('office', 'office-school-supplies'),
}

spec = importlib.util.spec_from_file_location('cj', os.path.join(os.path.dirname(__file__), 'import-cj-links.py'))
cj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cj)


def slugify(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


def sql(s):
    return "'" + str(s).replace("'", "''") + "'"


def read_rows(path):
    existing = {l for l in Path('data/products.txt').read_text(encoding='utf-8').splitlines() if l}
    items = {}
    for row in csv.DictReader(open(path, encoding='utf-8-sig', newline='')):
        slug = row['slug'].strip()
        name, brand = row['title'].strip(), row['brand'].strip()
        url, image = row['affiliate_url'].strip(), row['image_url'].strip()
        category = row['category'].strip()
        if not slug or not name or not url or not image:
            raise ValueError(f'Incomplete row for {slug!r}')
        if url[:8] != 'https://' or image[:8] != 'https://':
            raise ValueError(f'Non-https URLs for {slug!r}')
        if not re.fullmatch(r'\d+(?:\.\d+)?', row['price']) or not re.fullmatch('[A-Z]{3}', row['currency']):
            raise ValueError(f'Invalid price or currency for {slug!r}')
        Decimal(row['price'])
        if category not in CATEGORY_TYPES:
            raise ValueError(f'Unmapped category {category!r} for {slug!r}')
        if slug in items:
            raise ValueError(f'Duplicate CSV slug: {slug!r}')
        if slug in existing and not (Path('journal') / slug / 'index.html').exists():
            raise ValueError(f'Slug already published by another catalog: {slug!r}')
        dept, kind = CATEGORY_TYPES[category]
        record = [name, row['price'], row['currency'], brand, image, url, row['meta_description'].strip()]
        items[slug] = dict(slug=slug, name=name, brand=brand, category=category, dept=dept, type=kind,
                           rec=record, row=row)
    if not items:
        raise ValueError('The CSV contained no products')
    return items


def write_migration(items):
    payload = sorted((i['slug'], i['row'], i['dept'], i['type']) for i in items.values())
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:12]
    if glob.glob(f'netlify/database/migrations/*_import_carson_dellosa_{fingerprint}.sql'):
        return
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d%H%M%S')
    path = f'netlify/database/migrations/{stamp}_import_carson_dellosa_{fingerprint}.sql'
    with open(path, 'x', encoding='utf-8') as f:
        f.write('-- Carson Dellosa Education catalog CSV.\n')
        f.write('''INSERT INTO awin_catalog_products
  (slug, name, price, currency, brand, merchant, category, department, product_type, image_url, affiliate_url, description, source_data)
VALUES\n''')
        values = []
        for slug, row, dept, kind in payload:
            extra = {k: row[k] for k in ('sku', 'grade', 'format', 'original_price', 'catalog_updated') if row.get(k)}
            fields = (slug, row['title'].strip(), row['price'], row['currency'], row['brand'].strip(), MERCHANT,
                      row['category'].strip(), dept, kind, row['image_url'].strip(), row['affiliate_url'].strip(),
                      row['meta_description'].strip(), json.dumps(extra, ensure_ascii=False, separators=(',', ':')))
            values.append('(' + ','.join(map(sql, fields)) + '::jsonb)')
        f.write(',\n'.join(values) + '\nON CONFLICT (slug) DO UPDATE SET name=EXCLUDED.name, price=EXCLUDED.price,\n'
                '  currency=EXCLUDED.currency, brand=EXCLUDED.brand, merchant=EXCLUDED.merchant, category=EXCLUDED.category,\n'
                '  department=EXCLUDED.department, product_type=EXCLUDED.product_type, image_url=EXCLUDED.image_url,\n'
                '  affiliate_url=EXCLUDED.affiliate_url, description=EXCLUDED.description, source_data=EXCLUDED.source_data;\n')


def build_products(items):
    shards = {n: cj.read_json(f'data/img/{n}.json', {}) for n in range(SHARDS)}
    by_brand, groups = {}, {}
    for slug, i in items.items():
        shards[cj.shard_of(slug)][slug] = i['rec']
        bslug = slugify(i['brand'])
        by_brand.setdefault(bslug, []).append(slug)
        for key in (f'brand-{bslug}', f'dept-{i["dept"]}', f'type-{i["type"]}'):
            groups.setdefault(key, []).append(slug)
    for n, data in shards.items():
        cj.write_json(f'data/img/{n}.json', data)
    slugs = list(dict.fromkeys(list(items) + [l for l in Path('data/products.txt').read_text(encoding='utf-8').splitlines() if l]))
    Path('data/products.txt').write_text('\n'.join(slugs) + '\n', encoding='utf-8')
    for key, added in groups.items():
        path = f'data/list/{key}.json'
        current = cj.read_json(path, [])
        have = set(current)
        cj.write_json(path, current + [s for s in added if s not in have])
    return by_brand


def brand_pages(items, by_brand):
    template = Path(BRAND_TEMPLATE).read_text(encoding='utf-8')
    template = re.sub(r'(<summary><span class="side-link side-heading">Shop by brand</span></summary>).*?(</details>)',
                      r'\1<a class="side-link sub" href="/brands/">Browse all brands</a>\2', template, flags=re.S)
    names, links, new_pages = {}, {}, []
    for slug, i in items.items():
        bslug = slugify(i['brand'])
        names.setdefault(bslug, i['brand'])
        links.setdefault(bslug, i['rec'][5])
    for bslug, name in sorted(names.items()):
        path = f'shop/brand/{bslug}/index.html'
        count = len(cj.read_json(f'data/list/brand-{bslug}.json', []))
        if os.path.exists(path):
            h = open(path, encoding='utf-8').read()
            h = re.sub(r'<p class="muted">[\d,]+ products</p>', f'<p class="muted">{count:,} products</p>', h, count=1)
            h = re.sub(r'content="Shop [\d,]+ ', f'content="Shop {count:,} ', h, count=1)
        else:
            e = html.escape(name, quote=True)
            h = cj.page_from(template, f'/shop/brand/{bslug}/', e, f'Shop {count:,} {e} products and deals.',
                             f'Shop {e}', f'{count:,} products', f'/data/list/brand-{bslug}.json')
            h = h.replace('class="side-link sub active"', 'class="side-link sub "')
            new_pages.append(f'{cj.SITE}/shop/brand/{bslug}/')
        cj.write_page(path, h)
    for path in ('brands.json', 'data/brands.json'):
        brands = cj.read_json(path, [])
        have = {cj.slugify(b[0]) for b in brands}
        brands += [[names[b], links[b]] for b in names if b not in have]
        cj.write_json(path, sorted(brands, key=lambda b: b[0].casefold()))
    return new_pages


def journal_articles(items):
    template = Path(JOURNAL_TEMPLATE).read_text(encoding='utf-8')
    head, rest = template.split('<article class="post">', 1)
    tail = rest.split('</article>', 1)[1]
    for slug, i in items.items():
        title, meta = i['name'], i['rec'][6] or i['name']
        body = re.sub(r'^<article[^>]*>', '', i['row']['article_html'].strip())
        body = re.sub(r'</article>\s*$', '', body).strip()
        words = len(re.sub(r'<[^>]+>', ' ', body).split())
        buttons = (f'<a class="btn btn-gold" href="{html.escape(i["rec"][5], quote=True)}" target="_blank" '
                   f'rel="sponsored nofollow noopener">Buy at {html.escape(MERCHANT)} →</a>'
                   f'<a class="btn btn-dark" href="/shop/{slug}/">View product details →</a>')
        top = f'<!-- dx-cta-top -->\n<div class="dx-brand-cta dx-cta-top">{buttons}</div>\n<!-- /dx-cta-top -->'
        bottom = f'<!-- dx-cta-bottom -->\n<div class="dx-brand-cta dx-cta-bottom">{buttons}</div>\n<!-- /dx-cta-bottom -->'
        canonical = f'{cj.SITE}/journal/{slug}/'
        topic = i['category']
        ld = json.dumps({"@context": "https://schema.org", "@type": "Article", "headline": title,
                         "description": meta, "mainEntityOfPage": canonical, "inLanguage": "en",
                         "datePublished": TODAY, "dateModified": TODAY,
                         "author": {"@type": "Organization", "name": "Dealux"},
                         "publisher": {"@type": "Organization", "name": "Dealux", "url": cj.SITE}},
                        ensure_ascii=False).replace('</', '<\\/')
        h = head
        h = re.sub(r'<html lang="[^"]*">', '<html lang="en">', h)
        h = re.sub(r'<title>.*?</title>', lambda m: f'<title>{html.escape(title, quote=True)} — Dealux Journal</title>', h, flags=re.S)
        h = re.sub(r'(<meta name="description" content=")[^"]*"', lambda m: m[1] + html.escape(meta, quote=True) + '"', h)
        h = re.sub(r'(<meta (?:property|name)="(?:og|twitter):description" content=")[^"]*"',
                   lambda m: m[1] + html.escape(meta, quote=True) + '"', h)
        h = re.sub(r'(<meta (?:property|name)="(?:og|twitter):title" content=")[^"]*"',
                   lambda m: m[1] + html.escape(title, quote=True) + '"', h)
        img = i['rec'][4]
        if '<meta property="og:image"' in h:
            h = re.sub(r'(<meta property="og:image" content=")[^"]*"', lambda m: m[1] + html.escape(img, quote=True) + '"', h)
        else:
            h = h.replace('<meta property="og:url"',
                          f'<meta property="og:image" content="{html.escape(img, quote=True)}">\n<meta property="og:url"', 1)
        h = re.sub(r'<link rel="canonical" href="[^"]*">', lambda m: f'<link rel="canonical" href="{canonical}">', h)
        h = re.sub(r'<meta property="og:url" content="[^"]*">', lambda m: f'<meta property="og:url" content="{canonical}">', h)
        h = re.sub(r'<script type="application/ld\+json">.*?</script>',
                   lambda m: f'<script type="application/ld+json">{ld}</script>', h, count=1, flags=re.S)
        page = (h + '<article class="post">\n  <a class="muted" href="/journal/">← The Journal</a>\n'
                f'  <span class="eyebrow">{html.escape(topic)} · {max(1, round(words / 200))} min read</span>\n'
                f'  <h1>{html.escape(title, quote=True)}</h1>\n  \n{top}\n'
                '  <div class="post-body"><div class="post-content">\n'
                '<p class="disclosure"><em>Disclosure: Dealux may earn a commission on purchases made through links '
                'on this page, at no extra cost to you.</em></p>\n'
                f'{body}\n{bottom}\n</div></div>\n  \n</article>' + tail)
        out = Path('journal') / slug
        out.mkdir(parents=True, exist_ok=True)
        (out / 'index.html').write_text(page, encoding='utf-8')
    return len(items)


def sitemaps(slugs, pages):
    existing = sorted((f for f in glob.glob('sitemap-shop-products-*.xml')
                       if re.fullmatch(r'sitemap-shop-products-\d+\.xml', f)),
                      key=lambda f: int(re.search(r'(\d+)', f).group(1)))
    present = set()
    for f in existing:
        present.update(re.findall(r'<loc>[^<]*/shop/([^<]+)</loc>', open(f, encoding='utf-8').read()))
    todo = [s for s in slugs if s not in present]
    nxt = int(re.search(r'(\d+)', existing[-1]).group(1)) + 1 if existing else 1
    for i in range(0, len(todo), 10000):
        name = f'sitemap-shop-products-{nxt}.xml'
        nxt += 1
        body = ''.join(f'  <url><loc>{cj.SITE}/shop/{html.escape(s)}</loc><lastmod>{TODAY}</lastmod></url>\n'
                       for s in todo[i:i + 10000])
        Path(name).write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + '</urlset>\n',
                              encoding='utf-8')
        index = Path('sitemap-index.xml')
        idx = index.read_text(encoding='utf-8')
        if f'<loc>{cj.SITE}/{name}</loc>' not in idx:
            idx = idx.replace('</sitemapindex>', f'  <sitemap><loc>{cj.SITE}/{name}</loc><lastmod>{TODAY}</lastmod></sitemap>\n</sitemapindex>')
            index.write_text(idx, encoding='utf-8')
    shop = Path('sitemap-shop.xml')
    sm = shop.read_text(encoding='utf-8')
    add = ''.join(f'  <url>\n    <loc>{u}</loc>\n    <lastmod>{TODAY}</lastmod>\n    <changefreq>weekly</changefreq>\n    <priority>0.7</priority>\n  </url>\n'
                  for u in pages if f'<loc>{u}</loc>' not in sm)
    if add:
        shop.write_text(sm.replace('</urlset>', add + '</urlset>'), encoding='utf-8')


def main(path):
    items = read_rows(path)
    write_migration(items)
    by_brand = build_products(items)
    pages = brand_pages(items, by_brand)
    articles = journal_articles(items)
    sitemaps(list(items), pages)
    print(f'{len(items):,} products, {len(by_brand):,} brands, {articles:,} journal articles')


if __name__ == '__main__':
    main(sys.argv[1])
