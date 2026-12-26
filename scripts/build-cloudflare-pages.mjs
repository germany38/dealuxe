// Rebuilds .cloudflare-pages/, the folder Cloudflare Pages publishes for dealuxapp.com (see wrangler.toml).
//
// Cloudflare's free plan allows 20,000 files per deploy. The site now fits under that, so every
// section is copied in as a real file and Cloudflare serves it itself:
//  - Real copies, not symlinks: Cloudflare's build doesn't follow symlinks, so they failed the deploy.
//    Static files are free and unlimited, so they don't count toward the 100,000 requests/day limit.
//  - The PROXIED mechanism below is kept for headroom: if the site grows past the limit, the
//    lowest-traffic sections in PROXY_ORDER are forwarded to Netlify (functions/[[path]].js) one by
//    one until it fits, so a growing site never fails the build.
//
// Cloudflare runs `node scripts/build-cloudflare-pages.mjs` as its build command on every push.
// The output folder is generated, so it is git-ignored and not committed.
// It fails if the deploy would exceed MAX_FILES. Netlify ignores the folder because its name starts with a dot.

import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');

// Keep the sitemaps in sync with the deployed data: validated against the same
// shards the product renderer reads, so broken URLs never reach search engines.
const sitemaps = spawnSync(process.execPath, [path.join(ROOT, 'scripts', 'build-sitemaps.mjs')], { stdio: 'inherit' });
if (sitemaps.status) process.exit(sitemaps.status);

const OUT = path.join(ROOT, '.cloudflare-pages');
// Set the Cloudflare build environment variable CF_PAGES_PLAN=paid after upgrading. The paid plan
// allows 100,000 files per deploy, so every section is published as static files: static requests
// are free and unlimited, and only /shop/<product>, /tickets/<event> and /.netlify/* still run Functions.
const PAID = String(process.env.CF_PAGES_PLAN || '').toLowerCase() === 'paid';
const MAX_FILES = PAID ? 99000 : 19900; // Plan limits are 100,000 / 20,000; keep headroom.

// Sections served through the forwarder instead of as Cloudflare files (free plan only).
// The forwarder fetches them from Netlify (functions/[[path]].js), and functions/_middleware.js
// edge-caches that HTML for an hour so repeat visits don't re-hit Netlify.
// BASE_PROXIED is always forwarded on the free plan. If the deploy would still exceed the free-plan
// file limit, the lowest-traffic sections in PROXY_ORDER are forwarded one by one until it fits, so a
// growing site never fails the build. The Journal joined them when the Awin article imports pushed the
// site past the limit: its pages are static on Netlify and edge-cached for an hour, so readers still
// get every article (Shop, tickets and /data stay as real files because Cloudflare's own Functions read
// the data shards with env.ASSETS.fetch, which only sees files published with the deploy).
// /exclusive/, /deals/ and /videos/ are no longer forwarded: their detail pages live in data
// shards and are rendered by Cloudflare Functions (functions/exclusive/[slug].js,
// functions/deals/[slug].js, functions/deals/promotions/[store].js, functions/videos/[slug].js),
// so they stay up even when the Netlify origin is down.
const BASE_PROXIED = PAID ? [] : [];
const PROXY_ORDER = PAID ? [] : ['jobs', 'entradas', 'journal'];

// Never published on Cloudflare: private, build-only or tooling files.
const PRIVATE = new Set([
  'exclusive-files', 'netlify', 'db', 'scripts', 'edge-functions', 'functions', 'node_modules',
  'cloudflare-pages', 'netlify.toml', 'wrangler.toml', 'package.json', 'package-lock.json',
  'deno.lock', 'fetch-products.js', 'dealux_products (1).csv', '_routes.json',
]);

// Always forwarded: Netlify functions (login, coins, Stripe downloads, etc.) and images.
const ALWAYS_PROXIED = ['/.netlify/*'];

function countFiles(p) {
  const st = fs.statSync(p);
  if (!st.isDirectory()) return 1;
  let n = 0;
  for (const name of fs.readdirSync(p)) {
    if (name === '.DS_Store' || name === 'node_modules' || name === '.git') continue;
    n += countFiles(path.join(p, name));
  }
  return n;
}

fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(OUT);

// _redirects/_headers are config, not counted as assets.
const countable = (name) => name !== '_redirects' && name !== '_headers';

// Decide which sections to forward before copying, so the free-plan file limit is never exceeded.
const entries = fs.readdirSync(ROOT).sort().filter((name) => !name.startsWith('.') && !PRIVATE.has(name));
const counts = {};
for (const name of entries) counts[name] = countable(name) ? countFiles(path.join(ROOT, name)) : 0;
const proxied = new Set(BASE_PROXIED.filter((name) => entries.includes(name)));
let total = entries.reduce((sum, name) => sum + (proxied.has(name) ? 0 : counts[name]), 0);
for (const name of PROXY_ORDER) {
  if (total <= MAX_FILES) break;
  if (!entries.includes(name) || proxied.has(name)) continue;
  proxied.add(name);
  total -= counts[name];
}
const PROXIED = [...proxied];

const copied = [];
for (const name of entries) {
  if (proxied.has(name)) continue;
  fs.cpSync(path.join(ROOT, name), path.join(OUT, name), {
    recursive: true,
    dereference: true,
    filter: (src) => !['.DS_Store', 'node_modules', '.git'].includes(path.basename(src)),
  });
  copied.push(name);
}

const routes = {
  version: 1,
  description: 'Generated by scripts/build-cloudflare-pages.mjs',
  include: [
    ...ALWAYS_PROXIED,
    ...PROXIED.flatMap((d) => [`/${d}`, `/${d}/*`]),
    '/shop/*',
    '/tickets/*',
    '/ads/*',
    '/exclusive/*',
    '/deals/*',
    '/videos/*',
  ],
  exclude: [
    '/ads/', '/ads/page/*',
    '/shop/', '/shop/brand/*', '/shop/department/*', '/shop/type/*',
    // The shared product shell is a static template, not a page: excluding it keeps
    // crawlers and prefetches (it used to draw ~275k requests a day) from burning
    // Function invocations. Legacy /shop/product/?p=<slug> URLs then render the
    // product client-side instead of via SSR — the shell's own script handles that.
    '/shop/product', '/shop/product/', '/shop/product/*',
    '/tickets/', '/tickets/show/*',
    '/exclusive/', '/exclusive/previews/*', '/exclusive/success/*',
    '/exclusive/exclusive.css', '/exclusive/exclusive.js', '/exclusive/success.js',
    '/deals/', '/deals/promotions/',
    '/videos/',
  ],
};
fs.writeFileSync(path.join(OUT, '_routes.json'), JSON.stringify(routes, null, 2) + '\n');

console.log(`Copied ${copied.length} entries, ${total} files (limit ${MAX_FILES}).`);
console.log(`Plan: ${PAID ? 'paid' : 'free'}. Forwarded to Netlify: ${PROXIED.map((d) => `/${d}/`).join(', ') || 'none'}`);
if (total > MAX_FILES) {
  console.error(`Too many files for Cloudflare Pages (${PAID ? 'paid' : 'free'} plan). Add another section to PROXIED.`);
  process.exit(1);
}
