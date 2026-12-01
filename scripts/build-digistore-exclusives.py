#!/usr/bin/env python3
"""Build the indexable Digistore24 Exclusives store at /digistore-exclusives/.

Sources:
  data/digistore-products.csv     approved Digistore24 products (name + affiliate link only)
  data/digistore-images.json      product image pulled from the offer's landing page
  data/digistore-pins.json        pins (with images) from the two Pinterest boards
  data/digistore-link-status.json link health from check-digistore-links.py

Products are deduplicated by name and affiliates whose redirect no longer resolves are
dropped. Products that also appear as a Pinterest pin are flagged as featured. Every card
shows an image: the real product shot where one is available, the matching pin image for
featured items, or a branded category cover otherwise. Commission figures are deliberately
not shown. A single static page plus an image sitemap keeps the site within its file limits.

Run: python3 scripts/build-digistore-exclusives.py
"""
import csv, datetime, html, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
SITE = 'https://dealuxapp.com'
PATH = '/digistore-exclusives/'
CSV = 'data/digistore-products.csv'
IMAGES = 'data/digistore-images.json'
PINS = 'data/digistore-pins.json'
STATUS = 'data/digistore-link-status.json'
COVERS_DIR = 'assets/digistore-covers'
TODAY = datetime.date.today().isoformat()
e = html.escape

# (key, label, gradient start, gradient end, keywords). First matching keyword wins.
CATEGORIES = [
    ('pets', 'Pets & Animals', '#b45309', '#fcd34d', ['dog', 'cat', 'pet', 'hund', 'katze', 'pferd', 'horse', 'vogel', 'bird', 'animal']),
    ('kids', 'Kids & Education', '#2563eb', '#93c5fd', ['kids', 'child', 'kinder', 'baby', 'school', 'teacher', 'education', 'learning', 'quiz', 'puzzle', 'schule', 'unterricht', 'malvorlage', 'coloring']),
    ('travel', 'Travel Guides', '#0891b2', '#67e8f9', ['travel', 'reise', 'urlaub', 'itinerary', 'trip', 'island', 'hawaii', 'costa rica', 'california', 'iceland', 'dresden', 'road trip']),
    ('plr', 'PLR & Resell Bundles', '#ca8a04', '#fde68a', ['plr', 'resell', 'private label', 'rebrand', 'mrr', 'bundle', 'mega pack', 'sammlung']),
    ('templates', 'Templates & Design', '#db2777', '#f9a8d4', ['template', 'vorlage', 'design', 'graphic', 'font', 'canva', 'psd', 'svg', 'planner', 'printable', 'mockup', 'presets', 'luts', 'icons']),
    ('ebooks', 'eBooks & Reading', '#7c3aed', '#c4b5fd', ['ebook', 'e-book', 'buch', 'book', 'kindle', 'pdf', 'roman', 'novel', 'lesen', 'reading', 'story', 'geschichte']),
    ('courses', 'Online Courses', '#0ea5e9', '#7dd3fc', ['course', 'kurs', 'training', 'academy', 'akademie', 'masterclass', 'webinar', 'workshop', 'tutorial', 'coaching', 'bootcamp', 'seminar']),
    ('software', 'Software & Apps', '#0f766e', '#5eead4', ['software', 'app', 'tool', 'plugin', 'editor', 'automation', 'system', 'saas', 'windows', 'generator', 'ai ']),
    ('health', 'Health & Fitness', '#ea580c', '#fdba74', ['health', 'fitness', 'weight', 'abnehm', 'diet', 'keto', 'yoga', 'workout', 'supplement', 'wellness', 'burn', 'slim', 'gesundheit', 'muskel']),
    ('marketing', 'Marketing & Affiliate', '#dc2626', '#fca5a5', ['affiliate', 'marketing', 'tiktok', 'instagram', 'social', 'facebook', 'seo', 'traffic', 'advertising', 'funnel', 'dropship', 'amazon fba', 'ecommerce', 'e-commerce', 'reels', 'youtube']),
    ('finance', 'Money & Investing', '#15803d', '#86efac', ['money', 'geld', 'income', 'profit', 'invest', 'trading', 'forex', 'crypto', 'cash', 'finance', 'finanzen', 'wealth', 'verdienen', 'einkommen']),
    ('personal', 'Personal Development', '#4338ca', '#a5b4fc', ['manifest', 'mindset', 'abundance', 'selbst', 'confidence', 'dating', 'love', 'relationship', 'beziehung', 'motivation', 'hypnose', 'nlp', 'glück']),
    ('home', 'Home & Garden', '#4d7c0f', '#bef264', ['garden', 'plant', 'herbal', 'garten', 'home', 'house', 'interior', 'cooking', 'recipe', 'rezept', 'food', 'kitchen', 'cleaning']),
    ('digital', 'Digital Download', '#6b7280', '#d1d5db', []),
]
CAT_BY_KEY = {c[0]: c for c in CATEGORIES}
STOP = {'the', 'and', 'a', 'an', 'to', 'of', 'for', 'with', 'your', 'you', 'this', 'that',
        'in', 'on', 'is', 'are', 'it', 'as', 'at', 'by', 'from', 'or', 'how', 'what'}
GENERIC = {'travel guide', 'digital pdf', 'pdf travel', 'online business', 'make money',
           'side hustle', 'digital product', 'digital products', 'step by step'}


def norm(s):
    return re.sub(r'[^a-z0-9]+', ' ', (s or '').lower()).strip()


def classify(name):
    n = ' ' + norm(name) + ' '
    for key, _label, _c1, _c2, kws in CATEGORIES:
        if any(k in n for k in kws):
            return key
    return 'digital'


def bigrams(n):
    toks = [t for t in n.split() if t not in STOP]
    return {' '.join(toks[i:i + 2]) for i in range(len(toks) - 1)}


def ensure_covers():
    os.makedirs(COVERS_DIR, exist_ok=True)
    for key, label, c1, c2, _k in CATEGORIES:
        path = os.path.join(COVERS_DIR, f'{key}.svg')
        words = label.split(' & ')
        line1 = e(words[0])
        line2 = e(('& ' + words[1]) if len(words) > 1 else '')
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 360" width="480" height="360" role="img" '
            f'aria-label="{e(label)}"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient></defs>'
            '<rect width="480" height="360" fill="url(#g)"/>'
            '<circle cx="400" cy="70" r="120" fill="#ffffff" opacity="0.12"/>'
            '<circle cx="70" cy="330" r="150" fill="#000000" opacity="0.08"/>'
            '<text x="34" y="56" font-family="Arial, Helvetica, sans-serif" font-size="20" font-weight="700" '
            'letter-spacing="3" fill="#ffffff" opacity="0.9">DIGISTORE24</text>'
            f'<text x="34" y="196" font-family="Arial, Helvetica, sans-serif" font-size="40" font-weight="800" fill="#ffffff">{line1}</text>'
            f'<text x="34" y="246" font-family="Arial, Helvetica, sans-serif" font-size="40" font-weight="800" fill="#ffffff">{line2}</text>'
            '<text x="34" y="316" font-family="Arial, Helvetica, sans-serif" font-size="19" fill="#ffffff" opacity="0.85">'
            'Digital product · instant access</text></svg>'
        )
        open(path, 'w', encoding='utf-8').write(svg)


def main():
    rows = list(csv.DictReader(open(CSV, encoding='utf-8-sig')))
    status = json.load(open(STATUS, encoding='utf-8')) if os.path.exists(STATUS) else {}
    offer_images = json.load(open(IMAGES, encoding='utf-8')) if os.path.exists(IMAGES) else {}
    pins = json.load(open(PINS, encoding='utf-8')) if os.path.exists(PINS) else []
    pin_data = [(norm(p['title']), p.get('image', '')) for p in pins]
    pin_bigrams = set().union(*[bigrams(pn) for pn, _ in pin_data]) if pin_data else set()
    pin_bigrams -= GENERIC

    def pin_image(name):
        n = norm(name)
        b = bigrams(n)
        for pn, img in pin_data:
            if img and (n in pn or pn in n or (b & bigrams(pn))):
                return img
        return ''

    def is_featured(name):
        n = norm(name)
        if len(n) < 6:
            return False
        return any(n in pn or pn in n for pn, _ in pin_data) or bool(bigrams(n) & pin_bigrams)

    items, seen_names, seen_links, dropped = [], set(), set(), 0
    for r in rows:
        name = re.sub(r'\s+', ' ', (r['name'] or '')).strip()
        link = (r['affiliate_url'] or '').strip()
        if not name or not link:
            continue
        key = norm(name)
        if key in seen_names or link in seen_links:
            continue
        st = status.get(link)
        if st is not None and not st.get('alive', True):
            dropped += 1
            continue
        seen_names.add(key)
        seen_links.add(link)
        cat = classify(name)
        featured = is_featured(name)
        image = offer_images.get(link) or (pin_image(name) if featured else '') or f'{SITE}/assets/digistore-covers/{cat}.svg'
        items.append(dict(name=name, link=link, cat=cat, featured=featured, image=image))

    items.sort(key=lambda it: (not it['featured'], CAT_BY_KEY[it['cat']][1], it['name'].lower()))
    ensure_covers()

    counts = {}
    for it in items:
        counts[it['cat']] = counts.get(it['cat'], 0) + 1

    def card(it):
        label = CAT_BY_KEY[it['cat']][1]
        cover = f'{SITE}/assets/digistore-covers/{it["cat"]}.svg'
        star = '<span class="dg-star" title="Featured on our Pinterest boards">★ Featured</span>' if it['featured'] else ''
        return (
            f'<a class="card dg-card" href="{e(it["link"], quote=True)}" target="_blank" rel="sponsored nofollow noopener" '
            f'data-name="{e(it["name"].lower(), quote=True)}" data-cat="{it["cat"]}" data-featured="{1 if it["featured"] else 0}">'
            f'<span class="dg-thumb"><img src="{e(it["image"], quote=True)}" alt="{e(it["name"], quote=True)}" '
            f'loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.onerror=null;this.src=\'{cover}\'"></span>'
            f'<span class="eyebrow">Digistore24 · {e(label)}</span>'
            f'<h3>{e(it["name"])}{star}</h3>'
            f'<span class="dg-cta">Get it on Digistore24 →</span></a>'
        )

    chips = '<button class="dg-chip active" data-filter="">All ({:,})</button>'.format(len(items))
    chips += f'<button class="dg-chip" data-filter="featured">★ Featured ({sum(1 for i in items if i["featured"])})</button>'
    chips += ''.join(f'<button class="dg-chip" data-filter="{k}">{e(CAT_BY_KEY[k][1])} ({c:,})</button>'
                     for k, c in sorted(counts.items(), key=lambda kv: -kv[1]))

    ld = {
        '@context': 'https://schema.org', '@type': 'CollectionPage',
        'name': 'Digistore24 Exclusives', 'url': f'{SITE}{PATH}',
        'description': f'Browse {len(items):,} curated Digistore24 digital products and affiliate offers.',
        'mainEntity': {'@type': 'ItemList', 'numberOfItems': len(items),
                       'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'name': it['name'], 'url': it['link']}
                                           for i, it in enumerate(items)]},
    }

    body = f"""<style>
.dg-hero{{margin:1.5rem 0}}
.dg-search{{max-width:520px;margin:1rem 0}}
.dg-chips{{display:flex;flex-wrap:wrap;gap:.5rem;margin:1rem 0}}
.dg-chip{{background:var(--panel);border:1px solid var(--line);color:var(--text);border-radius:999px;padding:.35rem .9rem;font:inherit;font-size:.85rem;cursor:pointer}}
.dg-chip.active{{border-color:var(--gold);color:var(--gold)}}
.dg-thumb{{display:block;aspect-ratio:4/3;background:var(--panel);border-radius:10px;overflow:hidden;margin-bottom:.5rem}}
.dg-thumb img{{width:100%;height:100%;object-fit:cover;display:block}}
.dg-card .dg-cta{{margin-top:auto;font-weight:600;color:var(--gold)}}
.dg-star{{color:var(--gold);font-size:.8rem;font-weight:600;margin-left:.4rem;white-space:nowrap}}
</style>
<section class="dg-hero">
  <span class="eyebrow">Dealux Directory</span>
  <h1>Digistore24 Exclusives</h1>
  <p class="muted">A curated, indexable store of {len(items):,} digital products, courses, ebooks and software sold through
  Digistore24. {sum(1 for i in items if i['featured'])} picks also feature on our Pinterest boards. Every listing opens the
  seller's own checkout page.</p>
  <input class="dg-search" type="search" id="dg-q" placeholder="Search {len(items):,} Digistore24 products…" aria-label="Search products">
  <div class="dg-chips">{chips}</div>
  <p class="muted" id="dg-count"></p>
</section>
<div class="grid" id="dg-grid">
{chr(10).join(card(it) for it in items)}
</div>
<script>
(function(){{
  var q=document.getElementById('dg-q'),grid=document.getElementById('dg-grid'),count=document.getElementById('dg-count');
  var cards=Array.prototype.slice.call(grid.children),filter='';
  document.querySelectorAll('.dg-chip').forEach(function(c){{c.addEventListener('click',function(){{
    document.querySelectorAll('.dg-chip').forEach(function(x){{x.classList.remove('active')}});
    c.classList.add('active');filter=c.getAttribute('data-filter');run();}});}});
  function run(){{
    var term=(q.value||'').trim().toLowerCase(),shown=0;
    cards.forEach(function(card){{
      var ok=(!term||card.getAttribute('data-name').indexOf(term)!==-1);
      if(ok&&filter==='featured')ok=card.getAttribute('data-featured')==='1';
      else if(ok&&filter)ok=card.getAttribute('data-cat')===filter;
      card.style.display=ok?'':'none';if(ok)shown++;}});
    count.textContent=shown.toLocaleString()+' products';
  }}
  q.addEventListener('input',run);run();
}})();
</script>"""

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="referrer" content="no-referrer-when-downgrade" />
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Digistore24 Exclusives — Digital Products &amp; Offers | Dealux</title>
<meta name="description" content="Browse {len(items):,} curated Digistore24 digital products, courses, ebooks and software offers. Search, filter and buy through the seller's official checkout.">
<link rel="canonical" href="{SITE}{PATH}">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta property="og:type" content="website">
<meta property="og:title" content="Digistore24 Exclusives — Dealux">
<meta property="og:description" content="A curated directory of {len(items):,} Digistore24 digital products and offers.">
<meta property="og:url" content="{SITE}{PATH}">
<meta property="og:image" content="{SITE}/assets/digistore-covers/digital.svg">
<link rel="icon" href="/favicon.ico">
<link rel="stylesheet" href="/assets/dealux.css">
<link rel="stylesheet" href="/assets/site.css?v=20261201b">
<script src="/assets/app.js?v=20261201a" defer></script>
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body data-page="digistore">
<header class="site-header">
  <div class="wrap header-row">
    <a class="logo" href="/">DEALUX</a>
    <nav class="main-nav">
      <a href="/shop/">Shop</a><a href="/exclusive/">Exclusives</a><a href="/digistore-exclusives/">Digistore24</a><a href="/deals/">Deals</a><a href="/brands/">Brands</a><a href="/journal/">Journal</a><a href="/jobs/">Jobs</a><a href="/tickets/">Tickets</a>
    </nav>
    <form class="header-search" action="/shop/" method="get" role="search">
      <input type="search" name="q" placeholder="Search products" aria-label="Search products">
    </form>
  </div>
</header>
<main class="wrap">
{body}
</main>
<footer class="site-footer">
  <div class="wrap">
    <p><a href="/guides/">Buying guides</a> · <a href="/about/">About &amp; editorial standards</a> · <a href="/legal">Privacy &amp; terms</a> · <a href="mailto:support@dealuxapp.com">Contact</a></p>
    <p>© 2026 Dealux. Some links are affiliate links; we may earn a commission at no cost to you.</p>
  </div>
</footer>
<script data-name="BMC-Widget" data-cfasync="false" src="https://cdnjs.buymeacoffee.com/1.0.0/widget.prod.min.js" data-id="dealuxfeed" data-description="Support me on Buy me a coffee!" data-message="Thank you for your contribution. We sincerely appreciate your support!" data-color="#FF813F" data-position="Left" data-x_margin="18" data-y_margin="18"></script>
</body>
</html>
"""
    os.makedirs('digistore-exclusives', exist_ok=True)
    open('digistore-exclusives/index.html', 'w', encoding='utf-8').write(page)

    # Image sitemap: the directory page plus the images it displays (capped at Google's 1000 limit).
    seen, image_entries = set(), []
    for it in items:
        if it['image'] in seen:
            continue
        seen.add(it['image'])
        image_entries.append(f'    <image:image><image:loc>{e(it["image"])}</image:loc><image:title>{e(it["name"])}</image:title></image:image>\n')
        if len(image_entries) >= 1000:
            break
    open('sitemap-digistore-images.xml', 'w', encoding='utf-8').write(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
        f'  <url><loc>{SITE}{PATH}</loc>\n{"".join(image_entries)}  </url>\n</urlset>\n')

    # Page sitemap (kept separately) and registration in the sitemap index.
    open('sitemap-digistore-exclusives.xml', 'w', encoding='utf-8').write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f'  <url><loc>{SITE}{PATH}</loc><lastmod>{TODAY}</lastmod><changefreq>weekly</changefreq><priority>0.8</priority></url>\n'
        '</urlset>\n')
    idx = open('sitemap-index.xml', encoding='utf-8').read()
    for name in ('sitemap-digistore-exclusives.xml', 'sitemap-digistore-images.xml'):
        loc = f'<loc>{SITE}/{name}</loc>'
        if loc not in idx:
            idx = idx.replace('</sitemapindex>', f'  <sitemap>{loc}<lastmod>{TODAY}</lastmod></sitemap>\n</sitemapindex>')
    open('sitemap-index.xml', 'w', encoding='utf-8').write(idx)

    withimg = sum(1 for i in items if 'digistore-covers' not in i['image'])
    print(f'{len(items):,} products ({sum(1 for i in items if i["featured"])} featured); '
          f'{withimg} real images + {len(items) - withimg} category covers; dropped {dropped} broken links')


if __name__ == '__main__':
    main()
