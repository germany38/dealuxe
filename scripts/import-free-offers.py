#!/usr/bin/env python3
"""Build the /free-offers/ hub and its article pages from the Dealux free-offers feed.

Usage: python3 scripts/import-free-offers.py

Reads data/feeds/dealux-free-offers-expanded.csv (a public-safe copy of the source feed; the
private publisher-commission columns are deliberately not part of this file). Records are keyed by
advertiserId so re-running never duplicates an offer. Only records whose publication_status is
"ready_for_editorial_review" are published; anything beginning with "hold_" stays unpublished until
its commission terms and compliance requirements are verified.

Outputs (all re-runnable):
  free-offers/index.html            the hub with the six filter categories
  free-offers/<slug>/index.html     one SEO article page per published offer
  data/free-offers.json             public manifest of published offers
  sitemap-free-offers.xml           the hub plus every published article page
  sitemap-index.xml                 registers sitemap-free-offers.xml (idempotent)
"""
import csv
import html
import json
import re
from datetime import date
from pathlib import Path

csv.field_size_limit(10 ** 8)

SITE = 'https://dealuxapp.com'
TODAY = date.today().isoformat()
FEED = Path('data/feeds/dealux-free-offers-expanded.csv')
OUT = Path('free-offers')
READY = 'ready_for_editorial_review'

# offer_type -> (slug used by the filter buttons, human label shown on the site)
CATEGORY = {
    'free_signup': ('free-registrations', 'Free registrations'),
    'free_registration_and_entry': ('free-registrations', 'Free registrations'),
    'free_trial': ('free-trials', 'Free trials'),
    'free_app': ('free-apps', 'Free apps'),
    'free_game': ('free-games', 'Free games'),
    'free_comparison': ('free-price-comparisons', 'Free price comparisons'),
    'free_enquiry': ('business-enquiries', 'Business enquiries'),
}
# The exact order the user asked for.
CATEGORY_ORDER = [
    ('free-registrations', 'Free registrations'),
    ('free-trials', 'Free trials'),
    ('free-apps', 'Free apps'),
    ('free-games', 'Free games'),
    ('free-price-comparisons', 'Free price comparisons'),
    ('business-enquiries', 'Business enquiries'),
]

NAV = ('<a href="/free-offers/">Free Offers</a><a href="/shop/">Shop</a>'
       '<a href="/exclusive/">Exclusives</a><a href="/deals/">Deals</a>'
       '<a href="/brands/">Brands</a><a href="/journal/">Journal</a>'
       '<a href="/jobs/">Jobs</a><a href="/tickets/">Tickets</a>')

e = lambda s: html.escape(s or '', quote=True)


def head(lang, title, meta, canonical, ld):
    return f'''<!DOCTYPE html>
<html lang="{e(lang)}">
<head>
<meta charset="utf-8">
<meta name="referrer" content="no-referrer-when-downgrade" />
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} — Dealux Free Offers</title>
<meta name="description" content="{e(meta)}">
<link rel="canonical" href="{canonical}">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Dealux">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(meta)}">
<meta property="og:url" content="{canonical}">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="{e(title)}">
<meta name="twitter:description" content="{e(meta)}">
<link rel="icon" href="/favicon.ico">
<link rel="stylesheet" href="/assets/dealux.css">
<link rel="stylesheet" href="/assets/site.css?v=20261012b">
<link rel="stylesheet" href="/assets/free-offers.css?v=20261205">
<script src="/assets/app.js?v=20261012c" defer></script>
<script type="application/ld+json">{ld}</script>
</head>'''


def shell(body, nav_extra=''):
    return f'''<body data-page="free-offers">
<header class="site-header">
  <div class="wrap header-row">
    <a class="logo" href="/">DEALUX</a>
    <nav class="main-nav">{NAV}</nav>
    <form class="header-search" action="/shop/" method="get" role="search">
      <input type="search" name="q" placeholder="Search 420k+ products" aria-label="Search products">
    </form>
  </div>
</header>
{body}
<footer class="site-footer">
  <div class="wrap">
    <p><a href="/free-offers/">Free offers</a> · <a href="/guides/">Buying guides</a> · <a href="/about/">About &amp; editorial standards</a> · <a href="/legal">Privacy &amp; terms</a></p>
    <p>© 2026 Dealux. Some links are affiliate links; we may earn a commission at no cost to you.</p>
  </div>
</footer>
<script data-name="BMC-Widget" data-cfasync="false" src="https://cdnjs.buymeacoffee.com/1.0.0/widget.prod.min.js" data-id="dealuxfeed" data-description="Support me on a coffee!" data-message="Thank you for your contribution. We sincerely appreciate your support!" data-color="#FF813F" data-position="Left" data-x_margin="18" data-y_margin="18"></script>
</body>
</html>
'''


def offer_notes(r):
    """Extra, category-specific honesty notes the request asked for."""
    notes = []
    if r['offer_type'] == 'free_trial':
        notes.append('<p class="fo-honesty fo-trial">Free trial: access is free during the trial, then it '
                     'renews as a paid subscription unless you cancel before it ends. Check the current '
                     'price, the trial length and how to cancel before you sign up.</p>')
    if r['offer_type'] == 'free_comparison':
        notes.append('<p class="fo-honesty fo-compare">This is a free price-comparison service, not a free '
                     'product. Comparing offers costs nothing, but any tyres or goods you order from a '
                     'retailer are paid purchases.</p>')
    if r['offer_type'] == 'free_game':
        notes.append('<p class="fo-honesty fo-game">This is a free-to-play game, not a free product. '
                     'Optional in-game purchases may apply.</p>')
    if r['offer_type'] == 'free_enquiry':
        notes.append('<p class="fo-honesty fo-enquiry">This is an enquiry route, not an approval or a free '
                     'product. Any finance is subject to eligibility, terms and checks.</p>')
    return '\n'.join(notes)


def card(r, cat_slug, cat_label):
    img = e(r['image_url'])
    initial = e((r['brand'] or '?').strip()[:1].upper())
    return f'''<article class="fo-card" data-category="{cat_slug}" id="offer-{e(r['advertiserId'])}">
  <header class="fo-card-head">
    <span class="fo-logo"><span class="fo-logo-fallback" aria-hidden="true">{initial}</span><img src="{img}" alt="{e(r['brand'])} logo" loading="lazy" width="44" height="44" onerror="this.style.display='none'"></span>
    <span class="fo-badge">{e(r['offer_label'])}</span>
  </header>
  <h2 class="fo-title">{e(r['card_title'])}</h2>
  <p class="fo-desc">{e(r['card_description'])}</p>
  <p class="fo-terms"><b>Conditions:</b> {e(r['offer_terms'])}</p>
  {offer_notes(r)}
  <p class="fo-disc">{e(r['affiliate_disclosure'])}</p>
  <div class="fo-actions">
    <a class="btn btn-gold" href="{e(r['affiliate_url'])}" target="_blank" rel="sponsored nofollow noopener">{e(r['cta_text'])} &rarr;</a>
    <a class="fo-read" href="/free-offers/{e(r['slug'])}/">Read the guide &rarr;</a>
  </div>
  <span class="fo-meta">{e(r['region'])} · {e(r['language'])}</span>
</article>'''


def article_body(r):
    """The article_html minus its own outer <article> and leading <h1> (the page renders the h1)."""
    body = r['article_html'].strip()
    body = re.sub(r'^<article\b[^>]*>', '', body, count=1)
    body = re.sub(r'</article>\s*$', '', body, count=1)
    body = re.sub(r'^\s*<h1\b.*?</h1>\s*', '', body, count=1, flags=re.S)
    return body.strip()


def build():
    rows = list(csv.DictReader(open(FEED, encoding='utf-8-sig')))

    # advertiserId is the unique key; keep the first record seen for each id.
    unique, seen = [], set()
    for r in rows:
        aid = (r.get('advertiserId') or '').strip()
        if not aid or aid in seen:
            continue
        seen.add(aid)
        unique.append(r)

    published = []
    held = []
    for r in unique:
        status = (r.get('publication_status') or '').strip()
        if status == READY:
            published.append(r)
        else:  # hold_* stays private/unpublished until verified
            held.append((r.get('advertiserId'), r.get('brand'), status))

    manifest = []
    article_urls = []
    for r in published:
        cat_slug, cat_label = CATEGORY.get(r['offer_type'], ('free-registrations', 'Free offers'))
        canonical = f'{SITE}/free-offers/{r["slug"]}/'
        ld = json.dumps({
            "@context": "https://schema.org", "@type": "Article",
            "headline": r['article_title'], "description": r['card_description'],
            "mainEntityOfPage": canonical, "inLanguage": r['language'],
            "datePublished": TODAY, "dateModified": TODAY,
            "author": {"@type": "Organization", "name": "Dealux"},
            "publisher": {"@type": "Organization", "name": "Dealux", "url": SITE},
        }, ensure_ascii=False)
        disclosure = f'<p class="disclosure"><em>{e(r["affiliate_disclosure"])}</em></p>'
        cta = (f'<div class="fo-article-cta card">'
               f'<p><strong>{e(r["card_title"])}</strong></p>'
               f'<p class="muted">{e(r["offer_terms"])}</p>'
               f'<div class="fo-actions">'
               f'<a class="btn btn-gold" href="{e(r["affiliate_url"])}" target="_blank" rel="sponsored nofollow noopener">{e(r["cta_text"])} &rarr;</a>'
               f'<a class="btn btn-dark" href="/free-offers/">See all free offers &rarr;</a>'
               f'</div></div>')
        page = head(r['language'], r['article_title'], r['card_description'], canonical, ld) + '\n' + shell(f'''<main class="wrap">
  <article class="post fo-article">
    <a class="muted" href="/free-offers/">&larr; Free Offers</a>
    <span class="eyebrow">{e(cat_label)} · {e(r['region'])}</span>
    <h1>{e(r['article_title'])}</h1>
    <div class="dx-brand-cta dx-cta-top">
      <a class="btn btn-gold" href="{e(r['affiliate_url'])}" target="_blank" rel="sponsored nofollow noopener">{e(r['cta_text'])} &rarr;</a>
      <a class="btn btn-dark" href="/free-offers/">All free offers &rarr;</a>
    </div>
    <div class="post-body"><div class="post-content fo-content" lang="{e(r['language'])}">
{disclosure}
{article_body(r)}
    </div></div>
    {cta}
  </article>
</main>''')
        out = OUT / r['slug']
        out.mkdir(parents=True, exist_ok=True)
        (out / 'index.html').write_text(page, encoding='utf-8')
        article_urls.append(canonical)
        manifest.append({k: r[k] for k in (
            'advertiserId', 'brand', 'region', 'language', 'slug', 'offer_type',
            'offer_label', 'card_title', 'card_description', 'cta_text', 'offer_terms',
            'affiliate_disclosure', 'image_url', 'affiliate_url', 'article_title')}
            | {'category': cat_slug, 'category_label': cat_label})

    # --- hub ---------------------------------------------------------------------------------
    filters = ['<button class="fo-filter is-active" data-filter="all" aria-pressed="true">All offers</button>']
    for slug, label in CATEGORY_ORDER:
        filters.append(f'<button class="fo-filter" data-filter="{slug}" aria-pressed="false">{label}</button>')
    cards = '\n'.join(card(r, *CATEGORY.get(r['offer_type'], ('free-registrations', 'Free offers'))) for r in published)
    hub = head(
        'en', 'Free offers on Dealux — free accounts, trials, apps, games and price comparisons',
        'Explore free registrations, free trials, free apps, free-to-play games, free price comparisons '
        'and business enquiries. Clear conditions and affiliate disclosures on every offer.',
        f'{SITE}/free-offers/',
        json.dumps({"@context": "https://schema.org", "@type": "CollectionPage",
                    "name": "Dealux Free Offers", "url": f"{SITE}/free-offers/",
                    "inLanguage": "en"}, ensure_ascii=False)) + '\n' + shell(f'''<main class="wrap">
  <section class="fo-hero">
    <span class="eyebrow">Free offers · No spend required</span>
    <h1>Free offers worth exploring</h1>
    <p>Free accounts, free trials, free apps, free-to-play games, free price comparisons and business
    enquiries — collected in one place so you can browse without spending a penny. Every card shows the
    offer conditions and an affiliate disclosure up front.</p>
    <p class="muted">Dealux may earn a commission when you complete an eligible action through a link on
    this page. That never changes the price you pay; offers and terms can change, so always confirm the
    current details on the advertiser&rsquo;s site.</p>
  </section>
  <div class="fo-filters" role="group" aria-label="Filter free offers">
    {''.join(filters)}
  </div>
  <p class="fo-count" data-count aria-live="polite"></p>
  <section class="fo-grid" id="fo-grid">
{cards}
  </section>
  <p class="fo-empty" hidden>No published offers in this category yet. Check back soon.</p>
</main>
<script>
(function () {{
  var btns = Array.prototype.slice.call(document.querySelectorAll('.fo-filter'));
  var cards = Array.prototype.slice.call(document.querySelectorAll('.fo-card'));
  var count = document.querySelector('[data-count]');
  var empty = document.querySelector('.fo-empty');
  function apply(filter) {{
    var shown = 0;
    cards.forEach(function (c) {{
      var ok = filter === 'all' || c.getAttribute('data-category') === filter;
      c.hidden = !ok; if (ok) shown++;
    }});
    btns.forEach(function (b) {{
      var on = b.getAttribute('data-filter') === filter;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    }});
    if (count) count.textContent = shown + (shown === 1 ? ' offer' : ' offers') + ' shown';
    if (empty) empty.hidden = shown !== 0;
  }}
  btns.forEach(function (b) {{ b.addEventListener('click', function () {{ apply(b.getAttribute('data-filter')); }}); }});
  apply('all');
}})();
</script>''')
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'index.html').write_text(hub, encoding='utf-8')

    # --- public manifest ---------------------------------------------------------------------
    Path('data/free-offers.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    # --- sitemap -----------------------------------------------------------------------------
    urls = [f'  <url><loc>{SITE}/free-offers/</loc><lastmod>{TODAY}</lastmod>'
            f'<changefreq>weekly</changefreq><priority>0.9</priority></url>']
    for u in article_urls:
        urls.append(f'  <url><loc>{u}</loc><lastmod>{TODAY}</lastmod>'
                    f'<changefreq>monthly</changefreq><priority>0.7</priority></url>')
    Path('sitemap-free-offers.xml').write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + '\n'.join(urls) + '\n</urlset>\n', encoding='utf-8')

    idx = Path('sitemap-index.xml').read_text(encoding='utf-8')
    if 'sitemap-free-offers.xml' not in idx:
        entry = f'  <sitemap><loc>{SITE}/sitemap-free-offers.xml</loc><lastmod>{TODAY}</lastmod></sitemap>\n'
        idx = re.sub(r'(<sitemapindex[^>]*>\n)', r'\1' + entry, idx, count=1)
        Path('sitemap-index.xml').write_text(idx, encoding='utf-8')

    print(f'published {len(published)} offer article pages (hub at /free-offers/)')
    for aid, brand, status in held:
        print(f'  held (unpublished): {aid} {brand} [{status}]')
    print(f'manifest rows: {len(manifest)}')


if __name__ == '__main__':
    build()
