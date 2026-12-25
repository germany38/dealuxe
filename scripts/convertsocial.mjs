#!/usr/bin/env node
// ConvertSocial deep-link client for dealuxapp.com (server-side / build-time only).
//
// CONVERTSOCIAL_KEY is read from process.env and is never written to disk, never logged,
// and never bundled into any client-side file: this script only runs under Node.
//
// Subcommands:
//   node scripts/convertsocial.mjs check
//       Verifies the API key: GET /v1/public/website must return 200 and contain the
//       Dealux adspace with connectionStatus CONNECTED and status ACTIVE.
//   node scripts/convertsocial.mjs resolve [--file urls.txt] [url ...]
//       Resolves URLs (batched 100 at a time) through PUT /v1/public/resolve and caches
//       the iri -> deeplink mappings in .cache/convertsocial-links.json.
//   node scripts/convertsocial.mjs journal [--limit 100]
//       Collects Journal brand CTAs whose affiliate parameters are intact, resolves them
//       (cache-aware) and swaps in the ConvertSocial deeplink wherever resolved=true.
//       Articles that stay unresolved keep their existing affiliate link untouched.
//
// API credit budget: every HTTP call increments a counter and the run aborts rather than
// exceeding MAX_CALLS (20). 100 brands fit in a single resolve batch, so a full journal
// run costs one /website call plus one /resolve call.

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const CACHE_DIR = path.join(ROOT, '.cache');
const CACHE_FILE = path.join(CACHE_DIR, 'convertsocial-links.json');
const JOURNAL_DIR = path.join(ROOT, 'journal');

const API_BASE = 'https://api.convertsocial.net/v1/public';
const MAX_BATCH = 100;
const MAX_CALLS = Number(process.env.CONVERTSOCIAL_MAX_CALLS || 20);
const UNRESOLVED_TTL_MS = 7 * 24 * 60 * 60 * 1000; // re-ask failed URLs after a week
const SUB_ID = process.env.CONVERTSOCIAL_SUB_ID || 'journal';

const AWIN_AFFID = '2893129';
const PREMIUM_RE = /premium/i;

let apiCalls = 0;

function assertKey() {
  const key = process.env.CONVERTSOCIAL_KEY;
  if (!key) {
    console.error('CONVERTSOCIAL_KEY is not set. Export it before running this script.');
    process.exit(1);
  }
  return key;
}

async function apiCall(key, method, endpoint, body) {
  if (apiCalls >= MAX_CALLS) {
    throw new Error(`API call budget exhausted (${MAX_CALLS} calls). Nothing further was requested.`);
  }
  apiCalls += 1;
  const res = await fetch(`${API_BASE}${endpoint}`, {
    method,
    headers: {
      Accept: 'application/json',
      ...(body ? { 'Content-Type': 'application/json' } : {}),
      Authorization: `Bearer ${key}`,
    },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  return res;
}

function extractList(payload) {
  if (Array.isArray(payload)) return payload;
  if (payload && Array.isArray(payload.data)) return payload.data;
  return [];
}

async function fetchAdspaces(key) {
  const res = await apiCall(key, 'GET', '/website');
  const text = await res.text();
  if (res.status !== 200) {
    throw new Error(`GET /website returned ${res.status}: ${text.slice(0, 400)}`);
  }
  let payload;
  try {
    payload = JSON.parse(text);
  } catch {
    throw new Error('GET /website returned non-JSON body.');
  }
  return extractList(payload);
}

async function getAdspaceId(key) {
  const override = process.env.CONVERTSOCIAL_ADSPACE_ID;
  if (override) return { id: override, adspace: null };
  const adspaces = await fetchAdspaces(key);
  // The API reports approval as moderationStatus ("moderated"); accept the documented
  // connectionStatus/status fields too when a future API version uses them.
  const connected = (a) => (!a?.connectionStatus || a.connectionStatus === 'CONNECTED') &&
    (!a?.status || a.status === 'ACTIVE' || a.moderationStatus === 'moderated');
  const match = adspaces.find((a) =>
    String(a?.name || '').toLowerCase().includes('dealux') && connected(a));
  if (!match) {
    const seen = adspaces.map((a) => `${a?.name || '?'} (${a?.connectionStatus || a?.moderationStatus || '?'}/${a?.status || '?'})`).join(', ');
    throw new Error(`No CONNECTED+ACTIVE Dealux adspace found. Seen: ${seen || 'none'}`);
  }
  return { id: match.id, adspace: match };
}

function readCache() {
  try {
    return JSON.parse(fs.readFileSync(CACHE_FILE, 'utf8'));
  } catch {
    return { version: 1, adspaceId: null, savedAt: null, links: {} };
  }
}

function writeCache(cache) {
  fs.mkdirSync(CACHE_DIR, { recursive: true });
  cache.savedAt = new Date().toISOString();
  fs.writeFileSync(CACHE_FILE, JSON.stringify(cache, null, 2));
}

// Cache-aware resolve: anything already cached as resolved=true is served from disk;
// unresolved entries are retried only after UNRESOLVED_TTL_MS. Never more than MAX_BATCH
// URLs per API call.
async function resolveLinks(key, adspaceId, iris, { refresh = false } = {}) {
  const cache = readCache();
  if (cache.adspaceId && cache.adspaceId !== adspaceId) cache.links = {};
  cache.adspaceId = adspaceId;
  const now = Date.now();
  const wanted = [...new Set(iris.map((u) => u.replace(/\/$/, '')))];
  const result = new Map();
  const missing = [];
  for (const iri of wanted) {
    const hit = cache.links[iri];
    if (!hit) { missing.push(iri); continue; }
    if (hit.resolved) { result.set(iri, hit.deeplink); continue; }
    if (!refresh && now - Date.parse(hit.updatedAt || 0) < UNRESOLVED_TTL_MS) continue;
    missing.push(iri);
  }
  for (let i = 0; i < missing.length; i += MAX_BATCH) {
    const batch = missing.slice(i, i + MAX_BATCH);
    const res = await apiCall(key, 'PUT', '/resolve', { adspaceId, iris: batch, subId: SUB_ID });
    const text = await res.text();
    if (res.status !== 201) {
      throw new Error(`PUT /resolve returned ${res.status}: ${text.slice(0, 400)}`);
    }
    let payload;
    try {
      payload = JSON.parse(text);
    } catch {
      throw new Error('PUT /resolve returned non-JSON body.');
    }
    const items = extractList(payload);
    const seen = new Set();
    for (const item of items) {
      const iri = String(item?.iri || '').replace(/\/$/, '');
      if (!iri) continue;
      seen.add(iri);
      const resolved = item.resolved === true;
      cache.links[iri] = {
        iri,
        deeplink: resolved ? String(item.deeplink || '') : '',
        resolved,
        subId: SUB_ID,
        updatedAt: new Date().toISOString(),
      };
      if (resolved) result.set(iri, cache.links[iri].deeplink);
    }
    for (const iri of batch) {
      if (!seen.has(iri)) {
        cache.links[iri] = {
          iri, deeplink: '', resolved: false, subId: SUB_ID,
          updatedAt: new Date().toISOString(),
        };
      }
    }
  }
  writeCache(cache);
  return result;
}

// --- Journal integration ------------------------------------------------------

function ctaAnchors(article) {
  const anchors = [];
  const re = /<a class="btn btn-gold"([^>]*)>([\s\S]*?)<\/a>/g;
  let m;
  while ((m = re.exec(article))) {
    const href = (m[1].match(/href="([^"]+)"/) || [])[1];
    if (!href) continue;
    const label = m[2].replace(/<[^>]+>/g, '').replace(/→\s*$/, '').trim();
    anchors.push({ href, label });
  }
  return anchors;
}

function decode(value) {
  return String(value)
    .replace(/&amp;/g, '&').replace(/&quot;/g, '"')
    .replace(/&#0?39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>');
}

function parseAwin(href) {
  let url;
  try {
    url = new URL(decode(href));
  } catch {
    return null;
  }
  if (!/^https?:$/.test(url.protocol)) return null;
  if (!/awin1\.com$/.test(url.hostname) || url.pathname !== '/cread.php') return null;
  const mid = url.searchParams.get('awinmid');
  const affid = url.searchParams.get('awinaffid');
  if (!mid || affid !== AWIN_AFFID) return null;
  return { mid, ued: url.searchParams.get('ued') || '' };
}

// mid -> merchant destination URL, harvested from the Awin product feeds and brands.json
// so articles whose CTA link only carries awinmid+awinaffid still get an IRI to resolve.
function loadMerchantMap() {
  const map = new Map();
  const add = (href) => {
    if (!href) return;
    const mid = String(href).match(/awinmid=(\d+)/)?.[1];
    if (!mid || map.has(mid)) return;
    try {
      const ued = new URL(decode(href)).searchParams.get('ued');
      if (ued) map.set(mid, ued.replace(/\/$/, ''));
    } catch { /* not an Awin cread URL */ }
  };
  const readJson = (file) => {
    try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return null; }
  };
  for (const dir of ['data/awin', 'data/awin2']) {
    const dirPath = path.join(ROOT, dir);
    if (!fs.existsSync(dirPath)) continue;
    for (const name of fs.readdirSync(dirPath)) {
      const data = readJson(path.join(dirPath, name));
      if (!data) continue;
      for (const record of Object.values(data)) {
        if (Array.isArray(record) && record.length >= 6) add(record[5]);
      }
    }
  }
  const brands = readJson(path.join(ROOT, 'brands.json'));
  if (Array.isArray(brands)) for (const entry of brands) add(entry?.[1]);
  return map;
}

function collectJournalBrands() {
  const merchantMap = loadMerchantMap();
  const entries = new Map(); // iri -> { slugs, labels, href, mid }
  const files = fs.readdirSync(JOURNAL_DIR).filter((name) =>
    fs.existsSync(path.join(JOURNAL_DIR, name, 'index.html'))).sort();
  for (const slug of files) {
    const file = path.join(JOURNAL_DIR, slug, 'index.html');
    const html = fs.readFileSync(file, 'utf8');
    const start = html.indexOf('<article class="post">');
    if (start < 0) continue;
    const end = html.indexOf('</article>', start);
    const article = html.slice(start, end);
    for (const anchor of ctaAnchors(article)) {
      const raw = anchor.href;
      const awin = parseAwin(raw);
      if (!awin) continue; // affiliate parameters must be intact: user's awinaffid
      const label = decode(anchor.label);
      if (PREMIUM_RE.test(label) || PREMIUM_RE.test(slug)) continue;
      const iri = awin.ued
        ? awin.ued.replace(/\/$/, '')
        : (merchantMap.get(awin.mid) || '');
      if (!iri) continue;
      const key = iri.toLowerCase();
      if (!entries.has(key)) entries.set(key, { iri, slugs: [], labels: [], href: raw, mid: awin.mid });
      const entry = entries.get(key);
      if (!entry.slugs.includes(slug)) entry.slugs.push(slug);
      if (label && !entry.labels.includes(label)) entry.labels.push(label);
    }
  }
  return [...entries.values()];
}

function applyDeeplink(file, href, deeplink) {
  const html = fs.readFileSync(file, 'utf8');
  const start = html.indexOf('<article class="post">');
  const end = html.indexOf('</article>', start);
  const article = html.slice(start, end);
  const escapedDeeplink = deeplink.replace(/&/g, '&amp;');
  const next = article.replaceAll(`href="${href}"`, `href="${escapedDeeplink}"`);
  if (next === article) return 0;
  fs.writeFileSync(file, html.slice(0, start) + next + html.slice(end), 'utf8');
  return 1;
}

async function cmdJournal(key, { limit = 100, refresh = false } = {}) {
  const { id: adspaceId, adspace } = await getAdspaceId(key);
  console.log(`Adspace: ${adspace ? `${adspace.name} ` : ''}${adspaceId}`);
  const brands = collectJournalBrands().slice(0, limit);
  if (!brands.length) {
    console.log('No eligible journal brand CTAs found.');
    return;
  }
  console.log(`Resolving ${brands.length} brand URLs in batches of up to ${MAX_BATCH} (subId ${SUB_ID})...`);
  const resolved = await resolveLinks(key, adspaceId, brands.map((b) => b.iri), { refresh });
  const done = [];
  const skipped = [];
  for (const brand of brands) {
    const deeplink = resolved.get(brand.iri.replace(/\/$/, ''));
    if (!deeplink) { skipped.push(brand); continue; }
    for (const slug of brand.slugs) {
      const file = path.join(JOURNAL_DIR, slug, 'index.html');
      applyDeeplink(file, brand.href, deeplink);
    }
    done.push({ ...brand, deeplink });
  }
  console.log(`\nApplied ConvertSocial deeplinks to ${done.length} brand(s):`);
  for (const brand of done) {
    console.log(`  ${brand.slugs.join(', ')} [${brand.labels.join(' / ') || 'Visit site'}] -> ${brand.iri}`);
  }
  if (skipped.length) {
    console.log(`Left on their existing affiliate link (${skipped.length}):`);
    for (const brand of skipped) {
      console.log(`  ${brand.slugs.join(', ')} [${brand.labels.join(' / ') || 'Visit site'}] -> ${brand.iri}`);
    }
  }
}

async function cmdResolve(key, urls, { refresh = false } = {}) {
  const { id: adspaceId, adspace } = await getAdspaceId(key);
  console.log(`Adspace: ${adspace ? `${adspace.name} ` : ''}${adspaceId}`);
  const resolved = await resolveLinks(key, adspaceId, urls, { refresh });
  console.log(`\n${resolved.size}/${urls.length} resolved:`);
  for (const iri of urls) {
    const deeplink = resolved.get(iri.replace(/\/$/, ''));
    console.log(`  ${deeplink ? 'DEEPLINK ' : 'FALLBACK'} ${iri}${deeplink ? ' -> ' + deeplink : ''}`);
  }
}

async function cmdCheck(key) {
  const started = Date.now();
  const res = await apiCall(key, 'GET', '/website');
  const body = await res.text();
  console.log(`GET /website -> ${res.status} (${Date.now() - started}ms)`);
  if (res.status !== 200) {
    console.error(body.slice(0, 400));
    process.exit(1);
  }
  const adspaces = extractList(JSON.parse(body));
  console.log(`${adspaces.length} adspace(s) on this ConvertSocial account:`);
  for (const a of adspaces) {
    console.log(`  ${a?.id || '?'} ${a?.name || '?'} connectionStatus=${a?.connectionStatus || '?'} status=${a?.status || '?'}`);
  }
  const { id, adspace } = await getAdspaceId(key);
  if (process.env.CONVERTSOCIAL_ADSPACE_ID) {
    console.log(`Using CONVERTSOCIAL_ADSPACE_ID override: ${id}`);
  } else {
    console.log(`Dealux adspace: ${id} (CONNECTED + ACTIVE)`);
  }
  console.log(`\nReady. Next: node scripts/convertsocial.mjs resolve https://example.com/ (expect 201)`);
  if (adspace) console.log(`Adspace detail: ${JSON.stringify({ id: adspace.id, name: adspace.name })}`);
}

async function main() {
  const argv = process.argv.slice(2);
  const [cmd, ...rest] = argv;
  const flags = { refresh: rest.includes('--refresh'), limit: 100 };
  const limitIdx = rest.indexOf('--limit');
  if (limitIdx >= 0 && rest[limitIdx + 1]) flags.limit = Number(rest[limitIdx + 1]);
  const skip = new Set(['--refresh', '--limit']);
  if (limitIdx >= 0 && rest[limitIdx + 1]) skip.add(rest[limitIdx + 1]);
  const args = rest.filter((a) => !skip.has(a));
  const key = assertKey();
  if (cmd === 'check') {
    await cmdCheck(key);
  } else if (cmd === 'resolve') {
    let urls = args;
    const fileIdx = args.indexOf('--file');
    if (fileIdx >= 0) {
      urls = fs.readFileSync(args[fileIdx + 1], 'utf8').split(/\s+/).filter(Boolean);
    } else if (!urls.length && !process.stdin.isTTY) {
      urls = fs.readFileSync(0, 'utf8').split(/\s+/).filter(Boolean);
    }
    if (!urls.length) {
      console.error('Usage: node scripts/convertsocial.mjs resolve <url> [...]  (or --file urls.txt)');
      process.exit(1);
    }
    await cmdResolve(key, urls, flags);
  } else if (cmd === 'journal') {
    await cmdJournal(key, flags);
  } else {
    console.error('Usage: node scripts/convertsocial.mjs <check|resolve|journal> [--limit N] [--refresh]');
    process.exit(1);
  }
  console.log(`\nAPI calls used this run: ${apiCalls}/${MAX_CALLS}`);
}

main().catch((err) => {
  console.error(err.message);
  process.exit(1);
});
