#!/usr/bin/env python3
"""Publish three Journal articles that link to the Strawberrynet and Beauty Amora shop
sections and to the new /digistore-exclusives/ directory.

Run: python3 scripts/add-beauty-journal-articles.py
Then refresh the index with: python3 scripts/update-counts.py
"""
import html, json, re
from datetime import date
from pathlib import Path

SITE = 'https://dealuxapp.com'
TODAY = date.today().isoformat()
TEMPLATE = Path('journal/your-first-esim-a-beginner-s-guide-to-prepaid-travel-data/index.html').read_text(encoding='utf-8')
e = lambda s: html.escape(s, quote=True)

DISCLOSURE = ('<p class="disclosure"><em>Disclosure: Dealux may earn a commission on purchases made through links on '
              'this page, at no extra cost to you. Prices, stock and terms can change, so check the official site.</em></p>')

ARTICLES = [
    dict(
        slug='the-ultimate-guide-to-strawberrynet-why-millions-shop-here',
        title='The Ultimate Guide to Strawberrynet: Why Millions of Beauty Lovers Shop Here',
        description='How Strawberrynet grew into a global beauty giant, the seven reasons shoppers keep coming back, its main categories and how to save on luxury skincare, makeup and fragrance.',
        topic='Beauty',
        source='https://dealuxbestoffers.blogspot.com/2026/11/the-ultimate-guide-to-strawberrynet-why.html',
        source_label='the full Strawberrynet feature on our blog',
        shop='/shop/brand/strawberrynet/',
        shop_label='Shop Strawberrynet',
        body=f"""{DISCLOSURE}
<p>Buying luxury beauty online is a trust problem. You want the exact product, a genuine batch and a lower price than the high-street counter, without waiting weeks for a parcel from the other side of the world. Strawberrynet was built to solve that problem, and it now ships discounted designer beauty to customers in well over a hundred countries.</p>
<h2>What is Strawberrynet?</h2>
<p>Strawberrynet is an online beauty retailer that stocks skincare, makeup, fragrance and haircare from premium and hard-to-find brands. It buys in volume, sells at a discount and ships internationally, which is why it has become a default destination for people who already know what they want and are shopping to a budget.</p>
<h2>Why shoppers keep coming back</h2>
<ol>
<li><strong>Genuine stock.</strong> Products are sourced through authorised channels, so the batch and freshness matter as much as the price.</li>
<li><strong>Discounts on prestige brands.</strong> Designer fragrance and salon haircare routinely sit well below recommended retail.</li>
<li><strong>Selection.</strong> Tens of thousands of lines and hundreds of brands, including discontinued and international formulations that local counters no longer carry.</li>
<li><strong>Global delivery.</strong> One store that ships to your door regardless of where you live.</li>
<li><strong>Loyalty perks.</strong> Tiered membership discounts reward repeat buyers.</li>
<li><strong>Men's grooming and fragrance.</strong> A genuinely broad men's range, not an afterthought.</li>
<li><strong>Hard-to-find editions.</strong> Older and region-specific products that are difficult to source elsewhere.</li>
</ol>
<h2>Main categories to explore</h2>
<p>Prestige skincare and serums, high-performance makeup, designer and niche fragrance, and salon-grade haircare are the four pillars of the catalogue. If you are restocking a routine, compare the per-millilitre price against the counter price before you buy, and check the expiry note on older editions.</p>
<h2>How to save more</h2>
<p>Watch the clearance and last-chance sections, buy multi-packs when the per-unit price drops, and time purchases around seasonal promotions. Signing up for the newsletter usually unlocks a welcome offer.</p>
<h2>Final verdict</h2>
<p>Strawberrynet is a strong choice when you value authenticity and price together. It is a retailer, not a marketplace of unknown sellers, which keeps the experience predictable. You can browse the full range in our Strawberrynet section.</p>
<p class="cta"><a href="/shop/brand/strawberrynet/"><strong>Browse 15,000+ Strawberrynet products →</strong></a></p>
<p>Prefer the long version? Read <a href="{''}" rel="noopener" data-source>the full Strawberrynet feature on our blog</a>.</p>""",
    ),
    dict(
        slug='beauty-amora-review-asian-skincare-lovers-retailer',
        title='Beauty Amora Review: Why Asian Skincare Lovers Are Switching to This Retailer',
        description='A practical look at Beauty Amora, the K-Beauty and J-Beauty retailer: which brands it stocks, the skincare categories worth buying and how to save on authentic Asian beauty.',
        topic='Beauty',
        source='https://dealuxbestoffers.blogspot.com/2026/11/beauty-amora-review-why-asian-skincare.html',
        source_label='the full Beauty Amora review on our blog',
        shop='/shop/brand/beauty-amora/',
        shop_label='Shop Beauty Amora',
        body=f"""{DISCLOSURE}
<p>Korean and Japanese beauty moved from a niche interest to a mainstream routine, and the hard part changed with it. The problem is no longer discovering a viral essence or cushion foundation, it is buying it at a fair price without risking a counterfeit. Beauty Amora exists to close that gap.</p>
<h2>What is Beauty Amora?</h2>
<p>Beauty Amora is an online retailer focused on Asian beauty. It curates thousands of items sourced from South Korea and Japan, keeps a steady eye on what is currently trending in East Asia, and ships them internationally at prices that undercut marked-up resellers.</p>
<h2>What sets it apart</h2>
<ul>
<li><strong>Authenticity first.</strong> A curated catalogue sourced through authorised distributors rather than a free-for-all of third-party sellers.</li>
<li><strong>Trend coverage.</strong> Staples and rising indie brands sit side by side, so you can find both the classics and this season's viral picks.</li>
<li><strong>Frequent promotions.</strong> Tiered discount codes, clearance events and bundle savings reward larger orders.</li>
<li><strong>Breadth.</strong> Skincare, makeup, Japanese haircare and body care in one place.</li>
</ul>
<h2>Brands worth knowing</h2>
<p>Beauty of Joseon for heritage-infused skincare, SKIN1004 for Centella-based calming lines, COSRX for minimal high-concentration formulas, TIRTIR for weightless cushion makeup, Torriden for deep hydration and Shiseido for trusted Japanese haircare. These are the names most shoppers search for, and they are a good starting point if you are new to A-Beauty.</p>
<h2>Which categories to build around</h2>
<p>Start with a gentle first cleanser and a low-pH second cleanser, add a hydrating toner or essence, then target your main concern with a serum. Finish with a barrier cream and a lightweight SPF 50+ sunscreen. That skeleton covers most routines without over-buying.</p>
<h2>How to save on every order</h2>
<p>Combine items into fewer, larger orders to hit spend-tier discounts, check the clearance section before you check out, and look for twin-packs and curated sets that lower the per-unit price. New customers can usually claim a welcome offer.</p>
<h2>Final verdict</h2>
<p>If authenticity and price matter equally, Beauty Amora is a sensible one-stop shop for K-Beauty and J-Beauty. Browse the range in our Beauty Amora section.</p>
<p class="cta"><a href="/shop/brand/beauty-amora/"><strong>Browse 7,000+ Beauty Amora products →</strong></a></p>
<p>For the complete breakdown, read <a href="{''}" rel="noopener" data-source>the full Beauty Amora review on our blog</a>.</p>""",
    ),
    dict(
        slug='what-is-digistore24-digital-product-marketplace-guide',
        title='What Is Digistore24? A Practical Guide to the Digital Product Marketplace',
        description='How Digistore24 works, the advantages that matter for creators and affiliates, who it suits and where to browse thousands of vetted digital products and offers.',
        topic='Business',
        source='https://dealuxbestoffers.blogspot.com/2026/11/if-you-spend-any-time-building-online.html',
        source_label='the full Digistore24 guide on our blog',
        shop='/digistore-exclusives/',
        shop_label='Browse Digistore24 Exclusives',
        body=f"""{DISCLOSURE}
<p>If you spend any time building online, whether you sell digital products or promote them, you eventually run into the plumbing problem: payments, tax, delivery and tracking are a lot of moving parts to assemble from scratch. Digistore24 is one of the marketplaces that bundles all of it together, and that is why it keeps appearing in affiliate discussions.</p>
<h2>What is Digistore24?</h2>
<p>Digistore24 is a digital product marketplace and affiliate network. Vendors list courses, ebooks, software and memberships; it handles checkout, payment processing, VAT compliance and digital delivery. Affiliates can then promote those products and earn a commission on each sale, with tracking handled by the platform.</p>
<h2>The advantages that matter</h2>
<ol>
<li><strong>No monthly fee to start.</strong> You pay as you sell, which keeps the upfront cost of testing an offer low.</li>
<li><strong>A large catalogue.</strong> Thousands of vetted offers across dozens of niches, so there is usually something relevant to an audience.</li>
<li><strong>Built-in funnel tools.</strong> Cart building, order bumps and upsells turn a single sale into a higher-value order.</li>
<li><strong>Long attribution.</strong> A 180-day cookie window with cross-device tracking makes it easier to be credited for a sale that happens weeks later.</li>
<li><strong>Fast payouts.</strong> Regular payments keep cash flow manageable for small operations.</li>
<li><strong>Clear analytics.</strong> Conversion and performance metrics help you decide which offers to keep promoting.</li>
</ol>
<h2>Who benefits most</h2>
<p>Creators who want to sell a digital product without building a payment stack benefit from the checkout and compliance side. Affiliates who already have traffic benefit from the catalogue and attribution. Beginners benefit from being able to test a niche before committing money to it.</p>
<h2>Trade-offs to keep in mind</h2>
<p>A marketplace is not a guarantee of quality, so check the refund terms and the sales page before you promote or buy. Commission rates vary widely, and high commissions sometimes pair with weaker products. Treat the numbers as a filter, not a verdict.</p>
<h2>Where to start</h2>
<p>If you want to browse before you commit, we keep a curated, searchable directory of Digistore24 products and offers, including the picks featured on our Pinterest boards. It is a fast way to see what is actually available across the platform.</p>
<p class="cta"><a href="/digistore-exclusives/"><strong>Browse the Digistore24 Exclusives directory →</strong></a></p>
<p>For the complete walkthrough, read <a href="{''}" rel="noopener" data-source>the full Digistore24 guide on our blog</a>.</p>""",
    ),
]


def build(a):
    body = a['body'].replace('href="" rel="noopener" data-source', f'href="{a["source"]}" rel="noopener nofollow" data-source')
    article = f'''<article class="post">
  <a class="muted" href="/journal/">← The Journal</a>
  <span class="eyebrow">{e(a["topic"])} · 4 min read</span>
  <h1>{e(a["title"])}</h1>
  <div class="dx-brand-cta dx-cta-top"><a class="btn btn-gold" href="{a["shop"]}">{e(a["shop_label"])} →</a></div>
  <div class="post-body"><div class="post-content">
{body}
  </div></div>
</article>'''

    h, tail = TEMPLATE.split('<article class="post">', 1)
    tail = tail.split('</article>', 1)[1]
    canonical = f'{SITE}/journal/{a["slug"]}/'
    ld = json.dumps({"@context": "https://schema.org", "@type": "Article", "headline": a['title'],
                     "description": a['description'], "mainEntityOfPage": canonical, "inLanguage": "en",
                     "datePublished": TODAY, "dateModified": TODAY,
                     "author": {"@type": "Organization", "name": "Dealux"},
                     "publisher": {"@type": "Organization", "name": "Dealux", "url": SITE}}, ensure_ascii=False)
    h = re.sub(r'<title>.*?</title>', lambda m: f'<title>{e(a["title"])} — Dealux Journal</title>', h, count=1, flags=re.S)
    h = re.sub(r'(<meta name="description" content=")[^"]*"', lambda m: m[1] + e(a['description']) + '"', h, count=1)
    h = re.sub(r'(<meta property="og:title" content=")[^"]*"', lambda m: m[1] + e(a['title']) + '"', h, count=1)
    h = re.sub(r'(<meta property="og:description" content=")[^"]*"', lambda m: m[1] + e(a['description']) + '"', h, count=1)
    h = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{canonical}">', h, count=1)
    h = re.sub(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{canonical}">', h, count=1)
    h = re.sub(r'<script type="application/ld\+json">.*?</script>', f'<script type="application/ld+json">{ld}</script>', h, count=1, flags=re.S)
    return h + article + tail


def main():
    for a in ARTICLES:
        out = Path('journal') / a['slug']
        out.mkdir(parents=True, exist_ok=True)
        (out / 'index.html').write_text(build(a), encoding='utf-8')
        print('wrote', a['slug'])


if __name__ == '__main__':
    main()
