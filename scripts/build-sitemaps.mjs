// Rebuilds the sitemap set and sitemap-index.xml from verifiable sources, so the
// index only ever lists canonical URLs that actually resolve:
//   - products: every /shop/<slug> URL is checked against the real product shards
//     (data/awin, data/awin2, data/img — the same layers the product renderer uses),
//     so broken, retired or malformed URLs never reach search engines again.
//   - brands / types / departments / journal / jobs: one URL per directory that has
//     an index.html, so every listed URL is a real page.
//   - pages: the hand-maintained static pages (kept from sitemap-pages.xml).
// Products are split into files of at most 10,000 URLs (the Google limit is 50,000;
// 10k keeps Search Console per-file reporting readable). lastmod is deliberately
// omitted for generated URLs because there is no reliable per-URL date for them —
// a wrong lastmod is worse than none.
//
// Run manually after data imports: `node scripts/build-sitemaps.mjs`
// The Cloudflare Pages build runs it automatically (see scripts/build-cloudflare-pages.mjs).

import fs from 'node:fs';
import path from 'node:path';

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');
const DOMAIN = 'https://dealuxapp.com';
const MAX_URLS = 10000;

// Legacy product sitemaps, used as the product URL source on the first run only
// (after that the generated sitemap-products-*.xml files are the source of truth).
const LEGACY_PRODUCT_SITEMAPS = [
  'sitemap.xml',
  ...Array.from({ length: 27 }, (_, i) => `sitemap-shop-products-${i + 1}.xml`),
  'sitemap-shop-products-new-brands.xml',
  'sitemap-shop-products-pinterest.xml',
  'sitemap-shop-products-tutors.xml',
  'sitemap-amazon-products-1.xml',
  'sitemap-amazon-products-2.xml',
  'sitemap-appsumo-products.xml',
  'sitemap-awin-products-1.xml',
  'sitemap-awin-products-2.xml',
  'sitemap-awin-products-3.xml',
  ...fs.readdirSync(ROOT).filter((f) => /^sitemap-awin-products-export-.*\.xml$/.test(f) || /^sitemap-beauty-products-.*\.xml$/.test(f)),
].filter((f) => fs.existsSync(path.join(ROOT, f)));

// Superseded duplicates: removed from disk and from the index once regenerated.
const STALE_SITEMAPS = new Set([
  'sitemap.xml',
  ...LEGACY_PRODUCT_SITEMAPS.filter((f) => /^sitemap-(shop-products|amazon|appsumo|awin-products|beauty)/.test(f)),
  'sitemap-shop.xml',
]);

function shardSlugs() {
  const slugs = new Set();
  for (const dir of ['data/awin', 'data/awin2', 'data/img']) {
    const full = path.join(ROOT, dir);
    if (!fs.existsSync(full)) continue;
    for (const f of fs.readdirSync(full)) {
      if (!f.endsWith('.json')) continue;
      const text = fs.readFileSync(path.join(full, f), 'utf8');
      for (const m of text.matchAll(/"([a-z0-9][a-z0-9-]*)":\[/g)) slugs.add(m[1]);
    }
  }
  return slugs;
}

function productSlugs() {
  // Product URLs already listed in generated sitemaps, else in the legacy ones.
  // Reading the generated files first keeps the set stable from run to run.
  const generated = fs.readdirSync(ROOT)
    .filter((f) => /^sitemap-products-\d+\.xml$/.test(f))
    .sort((a, b) => Number(a.match(/\d+/)[0]) - Number(b.match(/\d+/)[0]));
  const sources = generated.length ? generated : LEGACY_PRODUCT_SITEMAPS;
  const slugs = new Set();
  for (const f of sources) {
    const text = fs.readFileSync(path.join(ROOT, f), 'utf8');
    for (const m of text.matchAll(/<loc>https:\/\/dealuxapp\.com\/shop\/([^<\s]+?)<\/loc>/g)) {
      const slug = decodeURIComponent(m[1]);
      // Product pages only: reserved section names and query URLs are not slugs.
      if (!slug || ['product', 'brand', 'department', 'type'].includes(slug) || slug.includes('?')) continue;
      slugs.add(slug);
    }
  }
  return slugs;
}

function dirUrls(section) {
  const full = path.join(ROOT, section);
  if (!fs.existsSync(full)) return [];
  return fs.readdirSync(full)
    .filter((name) => fs.existsSync(path.join(full, name, 'index.html')))
    .sort()
    .map((name) => `/${section}/${encodeURIComponent(name)}/`);
}

const urlsetHeader = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n';
const urlsetFooter = '\n</urlset>\n';

function writeSitemap(name, urls) {
  if (!urls.length) return null;
  fs.writeFileSync(path.join(ROOT, name),
    urlsetHeader + urls.map((u) => `<url><loc>${DOMAIN}${u}</loc></url>`).join('\n') + urlsetFooter);
  return name;
}

// ---- Build the URL sets ----
const shards = shardSlugs();
const wanted = productSlugs();
const valid = [...wanted].filter((s) => shards.has(s)).sort();
const invalid = wanted.size - valid.length;
if (valid.length < 1000 && shards.size > 1000) {
  console.error(`Only ${valid.length} of ${wanted.size} product URLs resolve against the data shards — refusing to shrink the sitemap; data imports look broken.`);
  process.exit(1);
}

const generated = [];
for (let i = 0; i < valid.length; i += MAX_URLS) {
  const file = `sitemap-products-${Math.floor(i / MAX_URLS) + 1}.xml`;
  if (writeSitemap(file, valid.slice(i, i + MAX_URLS).map((s) => `/shop/${encodeURIComponent(s)}`))) generated.push(file);
}
for (const [section, name] of [
  ['shop/brand', 'sitemap-brands.xml'],
  ['shop/type', 'sitemap-types.xml'],
  ['shop/department', 'sitemap-departments.xml'],
  ['journal', 'sitemap-journal.xml'],
  ['jobs', 'sitemap-jobs.xml'],
]) {
  if (writeSitemap(name, dirUrls(section))) generated.push(name);
}

// Hand-maintained sitemaps that stay as they are.
const kept = ['sitemap-pages.xml', 'sitemap-deals.xml', 'sitemap-deals-awin-1.xml', 'sitemap-deals-awin-2.xml',
  'sitemap-exclusive.xml', 'sitemap-free-offers.xml', 'sitemap-entradas.xml', 'sitemap-videos.xml', 'sitemap-tickets-1.xml']
  .filter((f) => fs.existsSync(path.join(ROOT, f)));

// Remove the superseded duplicates so they stop being crawled.
let removed = 0;
for (const f of STALE_SITEMAPS) {
  if (kept.includes(f) || generated.includes(f)) continue;
  fs.rmSync(path.join(ROOT, f), { force: true });
  removed++;
}

// ---- Regenerate the index ----
const index = '<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
  [...generated, ...kept]
    .map((f) => `<sitemap><loc>${DOMAIN}/${f}</loc></sitemap>`)
    .join('\n') + '\n</sitemapindex>\n';
fs.writeFileSync(path.join(ROOT, 'sitemap-index.xml'), index);

const allUrls = generated.reduce((sum, f) => sum + fs.readFileSync(path.join(ROOT, f), 'utf8').split('<url>').length - 1, 0);
console.log(`Generated ${generated.length} sitemaps with ${allUrls.toLocaleString('en-US')} URLs ` +
  `(${kept.length} existing sitemaps kept, ${removed} superseded files removed).`);
if (invalid) console.log(`Dropped ${invalid.toLocaleString('en-US')} product URLs that no longer resolve against the data shards.`);
for (const f of generated) {
  const n = fs.readFileSync(path.join(ROOT, f), 'utf8').split('<url>').length - 1;
  if (n > 50000) { console.error(`${f} exceeds the 50,000-URL sitemap limit.`); process.exit(1); }
}
