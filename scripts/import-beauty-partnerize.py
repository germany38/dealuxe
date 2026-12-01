#!/usr/bin/env python3
"""Import the Partnerize beauty feed (Strawberrynet + Beauty Amora) into the static shop.

Run: python3 scripts/import-beauty-partnerize.py data/feeds/dealux-beauty-all-22921.csv

Every row becomes a shop item at /shop/<slug> with its Partnerize click URL, price,
image and brand intact. Items are filed under the merchant's brand page and the
Hair & Beauty > Beauty Care department/type. Product data, brand/department/type
lists, the brand directory and the sitemaps are updated in place, so re-running with
the same CSV is a no-op.
"""
import collections, csv, hashlib, html, importlib.util, os, re, sys
from urllib.parse import urlparse, parse_qs, unquote

spec = importlib.util.spec_from_file_location('cj', os.path.join(os.path.dirname(__file__), 'import-cj-links.py'))
cj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cj)

# Partnerize camref / destination host -> display brand.
BRAND_HOSTS = {
    'strawberrynet.com': 'Strawberrynet',
    'beautyamora.com.au': 'Beauty Amora',
}
BRAND_CAMREF = {
    '1110lT9cJ': 'Strawberrynet',
    '1011l6vMhv': 'Beauty Amora',
}
DEPT, TYPE = 'hair-beauty', 'beauty-care'


def brand_for(link):
    u = urlparse(link)
    q = parse_qs(u.query)
    dest = urlparse(unquote(q.get('destination', [''])[0])).hostname or ''
    for host, name in BRAND_HOSTS.items():
        if dest == host or dest.endswith('.' + host):
            return name
    camref = ','.join(q.get('camref', []))
    for ref, name in BRAND_CAMREF.items():
        if ref in camref:
            return name
    if 'beautyamor' in link:
        return 'Beauty Amora'
    return 'Strawberrynet'


def main(path):
    rows = list(csv.DictReader(open(path, encoding='utf-8-sig')))
    items = []
    seen = set()
    for r in rows:
        link = (r['affiliate_url'] or '').strip()
        name = cj.clean_text(r['name'])
        if not link or not name:
            continue
        brand = brand_for(link)
        desc_label = cj.clean_text(r['description'])
        digest = hashlib.sha1(link.encode('utf-8')).hexdigest()[:8]
        slug = '-'.join(['beauty', cj.slugify(brand), cj.slugify(name)[:80].strip('-'), digest])
        if slug in seen:
            continue
        seen.add(slug)
        description = (f'{desc_label} from {brand}. ' if desc_label else f'From {brand}. ') + \
            'Compare the price and shop authentic products through Dealux.'
        rec = [name, r['price'].strip(), r['currency'].strip(), brand, r['image_url'].strip(), link, description]
        items.append(dict(slug=slug, brand=brand, rec=rec))

    # ---- product data: update only the shards these items live in ----
    by_shard = collections.defaultdict(dict)
    for i in items:
        by_shard[cj.shard_of(i['slug'])][i['slug']] = i['rec']
    for n, added in by_shard.items():
        shard = cj.read_json(f'data/img/{n}.json', {})
        changed = False
        for slug, rec in added.items():
            if shard.get(slug) != rec:
                shard[slug] = rec
                changed = True
        if changed:
            cj.write_json(f'data/img/{n}.json', shard)

    # ---- flat product index (client search) ----
    new_slugs = [i['slug'] for i in items]
    for p in ('data/products.txt', 'products.txt'):
        existing = set(open(p, encoding='utf-8').read().splitlines()) if os.path.exists(p) else set()
        add = [s for s in new_slugs if s not in existing]
        if add:
            with open(p, 'a', encoding='utf-8') as f:
                f.write(''.join(s + '\n' for s in add))

    # ---- brand / department / type lists ----
    def add_to_list(name, slugs):
        path = f'data/list/{name}.json'
        lst = cj.read_json(path, [])
        have = set(lst)
        lst += [s for s in slugs if s not in have]
        cj.write_json(path, lst)
        return len(lst)

    by_brand = collections.defaultdict(list)
    for i in items:
        by_brand[i['brand']].append(i['slug'])
    add_to_list(f'dept-{DEPT}', new_slugs)
    add_to_list(f'type-{TYPE}', new_slugs)

    template = open('shop/brand/3w/index.html', encoding='utf-8').read()
    template = re.sub(
        r'(<summary><span class="side-link side-heading">Shop by brand</span></summary>).*?(</details>)',
        r'\1<a class="side-link sub" href="/brands/">Browse all brands</a>\2', template, flags=re.S)

    brand_counts, brand_names, new_pages = {}, {}, []
    for brand, slugs in sorted(by_brand.items()):
        bslug = cj.slugify(brand)
        count = add_to_list(f'brand-{bslug}', slugs)
        brand_counts[bslug] = count
        brand_names[bslug] = brand
        page = f'shop/brand/{bslug}/index.html'
        if os.path.exists(page):
            h = open(page, encoding='utf-8').read()
            h = re.sub(r'<p class="muted">[\d,]+ products</p>', f'<p class="muted">{count:,} products</p>', h, count=1)
            h = re.sub(r'content="Shop [\d,]+ ', f'content="Shop {count:,} ', h, count=1)
        else:
            e = html.escape(brand, quote=True)
            h = cj.page_from(template, f'/shop/brand/{bslug}/', e,
                             f'Shop {count:,} {e} products, deals and offers.',
                             f'Shop {e}', f'{count:,} products', f'/data/list/brand-{bslug}.json')
            h = h.replace('class="side-link sub active"', 'class="side-link sub "')
            new_pages.append(f'{cj.SITE}/shop/brand/{bslug}/')
        os.makedirs(os.path.dirname(page), exist_ok=True)
        open(page, 'w', encoding='utf-8').write(h)

    # ---- brand affiliate links + directory ----
    for p in ('data/brands.json', 'brands.json'):
        brands = cj.read_json(p, [])
        have = {cj.slugify(b[0]) for b in brands}
        for brand in sorted(by_brand):
            bslug = cj.slugify(brand)
            if bslug in have:
                continue
            link = next(i['rec'][5] for i in items if i['brand'] == brand)
            brands.append([brand, link])
            have.add(bslug)
        brands.sort(key=lambda b: b[0].lower())
        cj.write_json(p, brands)
    cj.update_brand_directory(brand_counts, brand_names)

    # ---- sitemaps ----
    update_sitemaps(new_slugs, new_pages)
    print(f'{len(items):,} beauty products; {len(brand_counts)} brands; {len(new_pages)} new brand pages')


def update_sitemaps(slugs, pages):
    """Append new product/brand URLs to the numbered shop sitemaps and register them."""
    import datetime, glob, json
    today = datetime.date.today().isoformat()
    present = set()
    for f in glob.glob('sitemap-shop-products-*.xml'):
        present.update(re.findall(r'<loc>[^<]*/shop/([^<]+)</loc>', open(f, encoding='utf-8').read()))
    slugs = [s for s in slugs if s not in present]
    numbered = [int(m.group(1)) for f in glob.glob('sitemap-shop-products-*.xml')
                if (m := re.search(r'sitemap-shop-products-(\d+)\.xml$', f))]
    nxt = (max(numbered) + 1) if numbered else 1
    new_files = []
    for i in range(0, len(slugs), 10000):
        name = f'sitemap-shop-products-{nxt}.xml'
        nxt += 1
        body = ''.join(f'  <url><loc>{cj.SITE}/shop/{html.escape(s)}</loc><lastmod>{today}</lastmod></url>\n'
                       for s in slugs[i:i + 10000])
        open(name, 'w', encoding='utf-8').write(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + body + '</urlset>\n')
        new_files.append(name)

    sm = open('sitemap-shop.xml', encoding='utf-8').read()
    add = ''.join(f'  <url>\n    <loc>{u}</loc>\n    <lastmod>{today}</lastmod>\n    <changefreq>weekly</changefreq>\n    <priority>0.7</priority>\n  </url>\n'
                  for u in pages if f'<loc>{u}</loc>' not in sm)
    open('sitemap-shop.xml', 'w', encoding='utf-8').write(sm.replace('</urlset>', add + '</urlset>'))

    idx = open('sitemap-index.xml', encoding='utf-8').read()
    for name in new_files:
        loc = f'<loc>{cj.SITE}/{name}</loc>'
        if loc not in idx:
            idx = idx.replace('</sitemapindex>', f'  <sitemap>{loc}<lastmod>{today}</lastmod></sitemap>\n</sitemapindex>')
    open('sitemap-index.xml', 'w', encoding='utf-8').write(idx)


if __name__ == '__main__':
    main(sys.argv[1])
