#!/usr/bin/env node
// Generates standalone /journal articles that use ONLY ConvertSocial deeplinks —
// no Awin fallback, no other merchant links. Brand -> deeplink comes exclusively
// from .cache/convertsocial-links.json entries with resolved === true.
//
// Two brand sources are supported:
//   1. BRANDS below — matched against the resolved cache by store domain, so the
//      brand name has to appear in the shop's domain.
//   2. data/convertsocial-brands.json — explicit {brand, iri} pairs, for stores
//      whose domain does not contain the brand name (e.g. "FLEXTAIL" on
//      flextail.com, "Momcozy" on uk.momcozy.com).
//
// Usage: node scripts/convertsocial-articles.mjs [--force]
// Every generated page carries <meta name="affiliate-source" content="convertsocial">
// and a matching HTML comment; scripts/convertsocial-lint.mjs enforces that those
// pages contain no awinaffid and no non-ConvertSocial outbound link.
// Runs offline: zero ConvertSocial API calls.

import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const CACHE_FILE = path.join(ROOT, '.cache', 'convertsocial-links.json');
const MANIFEST_FILE = path.join(ROOT, '.cache', 'convertsocial-articles.json');
const BRAND_PAIRS_FILE = path.join(ROOT, 'data', 'convertsocial-brands.json');
const JOURNAL_DIR = path.join(ROOT, 'journal');
const SITE = 'https://dealuxapp.com';
const TODAY = new Date().toISOString().slice(0, 10);

const BRANDS = [
  'ABCCANOPY', 'Afewvibe LTD', 'Amazonliss', 'HelloSafe', 'Bakeup Beauty',
  'Bigfoot Kick', 'Blackview', 'booneealus jewelry', 'Brass Eye', 'Brookwood Med',
  'CrispyVPN', 'Thierry Lasry', 'Cotidié', 'CrazyDeelz', 'CurvelleBody',
  'Deal Genius', 'marblefordecor', 'MOJAWA', 'wanayou', 'Columnam',
  'Edge Comics Hub', 'DrinkWyse', '5in5.nl', 'Bella Maison USA', 'OKUN',
  'Wondershare', 'EXknight', 'FlyData', 'Fosi Audio', 'Gemone Diamonds',
  'GoodLuuk', 'Grove Flower & Toys', 'Hairmax',
];

// Brand names that do not literally appear in their store domain.
const ALIASES = {
  'amazonliss': 'bondoxhair',
  'grove flower & toys': 'groveflowerandtoys',
};

const PDF_CATEGORIES = [
  [/(beauty|skin|cosmetic|hair|makeup|mascara|perfume)/i, ['hair-and-beauty', 'Beauty']],
  [/(cloth|fashion|apparel|wear|jewel|eyewear|accessor)/i, ['clothing', 'Fashion']],
  [/(tech|electronic|vpn|software|phone|charger|audio|headphone|camera)/i, ['electronics', 'Tech']],
  [/(home|decor|furniture|kitchen|garden|blanket|curtain)/i, ['home-decor', 'Home']],
  [/(food|snack|drink|coffee|tea|cookie)/i, ['food-and-snacks', 'Food']],
  [/(health|wellness|supplement|medical|skin-?care)/i, ['wellness-and-massage', 'Wellness']],
  [/(travel|esim|luggage|hotel)/i, ['travel-and-connectivity', 'Travel']],
  [/(toy|kid|baby|pet)/i, ['toys-costumes-and-pets', 'Pets & Toys']],
];

const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
  .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const escAttr = esc;
const unesc = (s) => String(s).replace(/&amp;/g, '&').replace(/&quot;/g, '"')
  .replace(/&#0?39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>');

function slug(text) {
  return String(text).normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
}

function norm(text) {
  return String(text).normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
    .toLowerCase().replace(/[^a-z0-9]/g, '');
}

function domainCore(iri) {
  try {
    let host = new URL(iri).hostname.toLowerCase();
    host = host.replace(/^(www|store|us|uk|shop)\./, '');
    return norm(host.split('.').slice(0, -1).join('') || host);
  } catch {
    return '';
  }
}

function loadResolved() {
  let cache;
  try {
    cache = JSON.parse(fs.readFileSync(CACHE_FILE, 'utf8'));
  } catch {
    console.error(`Cannot read ${CACHE_FILE}. Run npm run convertsocial:journal first.`);
    process.exit(1);
  }
  const resolved = new Map();
  for (const [iri, entry] of Object.entries(cache.links || {})) {
    if (entry.resolved === true && /^https:\/\/[^\s]+$/.test(entry.deeplink || '')) {
      resolved.set(iri.replace(/\/$/, ''), entry.deeplink);
    }
  }
  return resolved;
}

function matchBrands(resolved) {
  const matches = new Map(); // brand -> { iri, deeplink }
  const taken = new Set();
  for (const brand of BRANDS) {
    const target = norm(ALIASES[brand.toLowerCase()] || brand);
    let hit = null;
    for (const iri of resolved.keys()) {
      if (taken.has(iri)) continue;
      const core = domainCore(iri);
      if (!core) continue;
      if (core === target || core.includes(target) || target.startsWith(core)) {
        hit = iri;
        break;
      }
    }
    if (!hit) {
      console.log(`SKIP ${brand}: no resolved ConvertSocial deeplink in cache (article not generated)`);
      continue;
    }
    taken.add(hit);
    matches.set(brand, { iri: hit, deeplink: resolved.get(hit) });
  }
  return matches;
}

// Explicit {brand, iri} pairs from data/convertsocial-brands.json. A store's domain
// does not always contain its brand name ("FLEXTAIL" on flextail.com, "Momcozy" on
// uk.momcozy.com), so these are matched by exact destination URL instead of by domain.
function matchBrandPairs(resolved) {
  const matches = new Map(); // brand -> { iri, deeplink }
  let doc;
  try {
    doc = JSON.parse(fs.readFileSync(BRAND_PAIRS_FILE, 'utf8'));
  } catch {
    console.log(`SKIP ${path.relative(ROOT, BRAND_PAIRS_FILE)}: unreadable (no explicit brand pairs)`);
    return matches;
  }
  for (const entry of doc.brands || []) {
    const brand = String(entry?.brand || '').trim();
    const iri = String(entry?.iri || '').replace(/\/$/, '');
    if (!brand || !iri) continue;
    const deeplink = resolved.get(iri);
    if (!deeplink) {
      console.log(`SKIP ${brand}: no resolved ConvertSocial deeplink in cache for ${iri}`);
      continue;
    }
    matches.set(brand, { iri, deeplink });
  }
  return matches;
}

// The deeplink already embedded in a generated page, so a kept (not regenerated)
// article keeps reporting the link it actually carries.
function deeplinkIn(html) {
  const m = html.match(/href="(https:\/\/[^"]*(?:whoozy\.co|convertsocial\.net)\/[^"]*)"/i);
  return m ? unesc(m[1]) : '';
}

function productName(iri) {
  try {
    const parts = new URL(iri).pathname.split('/').filter(Boolean);
    const last = parts[parts.length - 1] || '';
    if (/\/products?\//.test(iri) && last && !last.startsWith('?')) {
      return last.split('?')[0].replace(/-/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
    }
  } catch { /* homepage IRI */ }
  return '';
}

function pdfCategory(brand, iri) {
  const hay = `${brand} ${iri}`;
  for (const [re, cat] of PDF_CATEGORIES) if (re.test(hay)) return cat;
  return ['deals-and-smart-shopping', 'Deals'];
}

function shopPath(brand) {
  const brandSlug = slug(brand);
  const dir = path.join(ROOT, 'shop', 'brand', brandSlug);
  return fs.existsSync(dir) ? `/shop/brand/${brandSlug}/` : '/shop/';
}

function sections(brand, iri, deeplink) {
  const product = productName(iri);
  const productLine = product
    ? `One of the items Dealux readers most often look up from this brand is the <strong>${esc(product)}</strong>, listed on the merchant's own site at <a rel="sponsored nofollow noopener" target="_blank" href="${escAttr(deeplink)}">${esc(product)}</a>. Availability, sizes and current pricing always live on the official store, so check there before you buy.`
    : `Dealux readers can go straight to the official store at <a rel="sponsored nofollow noopener" target="_blank" href="${escAttr(deeplink)}">${esc(brand)}</a> to see everything currently on offer.`;
  return [
    [`What ${brand} Offers`,
     `<p>${esc(brand)} sells direct through its own online store, which means product details, stock levels and any running promotions come straight from the merchant rather than a marketplace middleman. ${productLine}</p>`],
    [`Why Shop ${brand} Direct`,
     `<p>Buying from the brand's own site has practical advantages: the full catalogue is in one place, bundle and clearance offers appear there first, and support requests go to the people who actually make or ship the product. For deal hunters, the store is also the fastest place to spot a price drop before it shows up anywhere else.</p>`],
    [`Buying Considerations`,
     `<p>Before you order, compare the current price against similar products in the same category, read the shipping and returns terms for your region, and check whether a sale event is about to start — many stores rotate promotions weekly. If a discount code is advertised on the store itself, apply it at checkout so you never pay more than you have to.</p>`],
    [`Final Word`,
     `<p>If ${esc(brand)} is on your shortlist, the quickest next step is to browse the store directly and confirm the details that matter to you. The button below takes you to the merchant through Dealux's tracking link.</p>`],
  ];
}

function page({ brand, iri, deeplink }) {
  const brandSlug = slug(brand);
  const artSlug = `cs-${brandSlug}-shopping-guide`;
  const title = `${brand} Shopping Guide: What to Know Before You Buy`;
  const description = `Independent ${brand} shopping guide from Dealux: what the brand sells, how to buy direct, and what to check before you order.`;
  const url = `${SITE}/journal/${artSlug}/`;
  const pdf = pdfCategory(brand, iri);
  const [pdfSlug, pdfLabel] = pdf;
  const cta = `<a class="btn btn-gold" href="${escAttr(deeplink)}" target="_blank" rel="sponsored nofollow noopener">Visit ${esc(brand)} →</a>`;
  const shopBtn = `<a class="btn btn-dark" href="${esc(shopPath(brand))}">Shop for ${esc(brand)} →</a>`;
  const pdfBtn = `<a class="btn btn-gold" href="/exclusive/?category=${esc(pdfSlug)}">Get the ${esc(pdfLabel)} PDF →</a>`;
  const body = sections(brand, iri, deeplink).map(([h, p]) => `<h2>${esc(h)}</h2>${p}`).join('');
  const disclosure = 'Disclosure: this page contains affiliate links. Dealux may earn a commission if you buy through them, at no extra cost to you. All outbound links on this page are ConvertSocial deep links to the official store.';
  const ld = JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'Article',
    headline: title,
    description,
    mainEntityOfPage: url,
    inLanguage: 'en',
    datePublished: TODAY,
    dateModified: TODAY,
    author: { '@type': 'Organization', name: 'Dealux' },
    publisher: { '@type': 'Organization', name: 'Dealux', url: SITE },
  });
  return { artSlug, title, html: `<!DOCTYPE html>
<html lang="en">
<head>
<!-- affiliate_source: convertsocial -->
<meta name="affiliate-source" content="convertsocial">
<meta name="monetag" content="9bc0a2d87c41c0dac408f78d380989a7">
<meta name="google-adsense-account" content="ca-pub-5723887718258446">
<meta charset="utf-8">
<meta name="referrer" content="no-referrer-when-downgrade" />
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)} — Dealux Journal</title>
<meta name="description" content="${escAttr(description)}">
<link rel="canonical" href="${url}">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Dealux">
<meta property="og:title" content="${escAttr(title)}">
<meta property="og:description" content="${escAttr(description)}">
<meta property="og:url" content="${url}">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="${escAttr(title)}">
<meta name="twitter:description" content="${escAttr(description)}">
<script type="application/ld+json">${ld}</script>
<link rel="icon" href="/favicon.ico">
<link rel="stylesheet" href="/assets/dealux.css?v=20261226a">
<link rel="stylesheet" href="/assets/site.css?v=20261226a">
<script src="/assets/app.js?v=20261226a" defer></script>
</head>
<body data-page="">
<header class="site-header">
  <div class="wrap header-row">
    <a class="logo" href="/">DEALUX</a>
    <nav class="main-nav">
      <a href="/shop/">Shop</a><a href="/exclusive/">Exclusives</a><a href="/deals/">Deals</a><a href="/brands/">Brands</a><a href="/journal/">Journal</a><a href="/jobs/">Jobs</a><a href="/tickets/">Tickets</a>
    </nav>
    <form class="header-search" action="/shop/" method="get" role="search">
      <input type="search" name="q" placeholder="Search 506k+ products" aria-label="Search products">
    </form>
  </div>
</header>
<main class="wrap">
<article class="post">
  <a class="muted" href="/journal/">← The Journal</a>
  <span class="eyebrow">Shopping Guide · 3 min read</span>
  <h1>${esc(title)}</h1>
<!-- dx-cta-top -->
<div class="dx-brand-cta dx-cta-top">${cta}${shopBtn}${pdfBtn}</div>
<!-- /dx-cta-top -->
  <div class="post-body"><div class="post-content">
<p class="disclosure"><em>${esc(disclosure)}</em></p>
${body}
<p><a rel="sponsored nofollow noopener" target="_blank" href="${escAttr(deeplink)}">Visit ${esc(brand)}</a></p>
<div class="card promo-card article-cta"><p><strong>Ready to take a closer look?</strong></p><span class="dx-brand-cta">${cta}${shopBtn}${pdfBtn}</span></div>
<p><em>${esc(disclosure)}</em></p>
</div></div>
</article>
</main>
<footer class="site-footer">
  <div class="wrap">
    <p>© 2026 Dealux. Some links are affiliate links; we may earn a commission at no cost to you.</p>
  </div>
</footer>
<script data-name="BMC-Widget" data-cfasync="false" src="https://cdnjs.buymeacoffee.com/1.0.0/widget.prod.min.js" data-id="dealuxfeed" data-description="Support me on Buy me a coffee!" data-message="Thank you for your contribution. We sincerely appreciate your support!" data-color="#FF813F" data-position="Left" data-x_margin="18" data-y_margin="18"></script>
</body>
</html>
` };
}

async function main() {
  const force = process.argv.includes('--force');
  const resolved = loadResolved();
  const matches = matchBrands(resolved);
  for (const [brand, entry] of matchBrandPairs(resolved)) matches.set(brand, entry);
  const manifest = [];
  let created = 0;
  for (const [brand, { iri, deeplink }] of matches) {
    const { artSlug, html } = page({ brand, iri, deeplink });
    const dir = path.join(JOURNAL_DIR, artSlug);
    const file = path.join(dir, 'index.html');
    if (fs.existsSync(file) && !force) {
      // Keep the page as it is and keep reporting the deeplink it actually carries,
      // so the manifest and the lint always agree with what is on disk.
      const existing = deeplinkIn(fs.readFileSync(file, 'utf8'));
      console.log(`KEEP ${artSlug} (already generated; use --force to regenerate)`);
      manifest.push({ slug: artSlug, brand, iri, deeplink: existing || deeplink });
      continue;
    }
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(file, html);
    created += 1;
    console.log(`WROTE /journal/${artSlug}/ [${brand}]`);
    manifest.push({ slug: artSlug, brand, iri, deeplink });
  }
  fs.writeFileSync(MANIFEST_FILE, JSON.stringify({
    version: 1, generatedAt: new Date().toISOString(), affiliateSource: 'convertsocial', articles: manifest,
  }, null, 2));
  console.log(`\n${created} article(s) generated, ${manifest.length} tracked in the manifest.`);
  if (created || force) {
    // Refresh journal.json, the /journal index cards and the journal sitemaps with the
    // existing tooling so the new pages are discoverable. journal_index.py is a module
    // without a __main__ entry, so call refresh() directly.
    execFileSync('python3', ['-c', "import sys; sys.path.insert(0, 'scripts'); import journal_index; journal_index.refresh()"], { cwd: ROOT, stdio: 'inherit' });
  }
}

main();
