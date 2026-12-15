#!/usr/bin/env node
// Import an AWIN CSV/CSV.GZ travel feed into small static JSON chunks.
// Usage: node scripts/import-travel-feed.mjs path/to/feed.csv.gz
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';

const input = process.argv[2];
if (!input) throw new Error('Usage: node scripts/import-travel-feed.mjs <feed.csv|feed.csv.gz>');

const outputDir = path.resolve('data/travel');
fs.mkdirSync(outputDir, { recursive: true });
for (const file of fs.readdirSync(outputDir)) fs.unlinkSync(path.join(outputDir, file));

const CATEGORIES = [
  ['airport-transfers', 'Airport Transfers'],
  ['travel-esims', 'Travel eSIMs'],
  ['vacation-rentals', 'Vacation Rentals'],
  ['tours-experiences', 'Tours & Experiences'],
  ['safaris-adventures', 'Safaris & Adventures'],
  ['airport-parking', 'Airport Parking'],
  ['accessible-transportation', 'Accessible Transportation']
];
const categoryMap = new Map(CATEGORIES);
const includedAdvertisers = new Set([
  'Airport Transfer Portal',
  'eSIMania.com - Buy eSIM for International Travel',
  'Plan B Rentals',
  'Booking Radar',
  'Compare Parking Prices UK',
  'AML Travel and Tours',
  'Cloud of Goods US',
  'Turnaa eSIM',
  'Willow Parking Ltd'
]);

function streamText(file) {
  const source = fs.createReadStream(file);
  return file.toLowerCase().endsWith('.gz') ? source.pipe(zlib.createGunzip()) : source;
}

// Small streaming CSV reader. AWIN descriptions contain quoted commas and newlines.
async function* rows(stream) {
  let text = '';
  for await (const part of stream) {
    text += part.toString('utf8');
    let start = 0, quoted = false;
    for (let i = 0; i < text.length; i++) {
      if (text[i] === '"') {
        if (quoted && text[i + 1] === '"') { i++; continue; }
        quoted = !quoted;
      } else if (!quoted && text[i] === '\n') {
        yield text.slice(start, i).replace(/\r$/, '');
        start = i + 1;
      }
    }
    text = text.slice(start);
  }
  if (text) yield text.replace(/\r$/, '');
}

function csvLine(line) {
  const cells = []; let cell = ''; let quoted = false;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (c === '"') {
      if (quoted && line[i + 1] === '"') { cell += '"'; i++; }
      else quoted = !quoted;
    } else if (c === ',' && !quoted) { cells.push(cell); cell = ''; }
    else cell += c;
  }
  cells.push(cell);
  return cells;
}

function classify(row) {
  const merchant = row.merchant_name;
  const raw = `${row.merchant_category} ${row.category_name} ${row.product_name}`.toLowerCase();
  if (merchant === 'Airport Transfer Portal') return 'airport-transfers';
  if (merchant.includes('eSIM') || /\besim\b|sim card|data plan/.test(raw)) return 'travel-esims';
  if (merchant === 'Plan B Rentals') return 'vacation-rentals';
  if (merchant === 'Booking Radar') return 'tours-experiences';
  if (merchant === 'AML Travel and Tours') return 'safaris-adventures';
  if (merchant === 'Cloud of Goods US') return 'accessible-transportation';
  if (merchant === 'Compare Parking Prices UK' || merchant === 'Willow Parking Ltd') return 'airport-parking';
  return null;
}

function routeAndVehicle(name) {
  const match = name.match(/^Airport Transfer:\s*(.+?)\s+to\s+(.+?)(?:\s+-\s+(.+))?$/i);
  if (!match) return { destination: '', route: '', vehicle: '' };
  return { destination: `${match[1]} to ${match[2]}`, route: `${match[1]} → ${match[2]}`, vehicle: match[3] || 'Transfer' };
}

function destination(row, category) {
  const route = routeAndVehicle(row.product_name);
  if (route.destination) return route;
  const name = row.product_name.replace(/\s+/g, ' ').trim();
  const inMatch = name.match(/\bin\s+([^,—]+(?:,\s*[^,—]+)?)/i);
  const dash = name.match(/\s[-–]\s(.+)$/);
  return {
    destination: (inMatch && inMatch[1]) || (dash && dash[1]) || (category === 'travel-esims' ? 'International travel' : ''),
    route: '',
    vehicle: category === 'airport-parking' ? (/meet and greet/i.test(name) ? 'Meet and greet' : /park and ride/i.test(name) ? 'Park and ride' : 'Airport parking') : ''
  };
}

const csv = rows(streamText(input));
const header = csvLine((await csv.next()).value);
const fields = new Map(header.map((name, i) => [name.replace(/^\uFEFF/, ''), i]));
const get = (cells, name) => cells[fields.get(name)] || '';
const byCategory = new Map(CATEGORIES.map(([key]) => [key, []]));
const seen = new Set();
let sourceRows = 0;
for await (const line of csv) {
  if (!line) continue;
  sourceRows++;
  const cells = csvLine(line);
  const row = Object.fromEntries(['aw_product_id','product_name','merchant_image_url','description','merchant_category','search_price','merchant_name','currency','aw_deep_link'].map(k => [k, get(cells, k)]));
  const category = classify(row);
  if (!category || !includedAdvertisers.has(row.merchant_name) || seen.has(row.aw_product_id)) continue;
  // Plan B's four software subscriptions are not visitor-facing destinations.
  if (row.merchant_name === 'Plan B Rentals' && /software|subscription|host/i.test(`${row.product_name} ${row.merchant_category}`)) continue;
  seen.add(row.aw_product_id);
  const place = destination(row, category);
  byCategory.get(category).push([row.aw_product_id, category, row.product_name, row.merchant_name, place.destination, place.route, row.description, category === 'vacation-rentals' && Number(row.search_price) === 1 ? '' : row.search_price, row.currency, row.merchant_image_url, place.vehicle, row.aw_deep_link]);
}

const chunks = [];
const search = [];
for (const [category, label] of CATEGORIES) {
  const records = byCategory.get(category).sort((a, b) => a[2].localeCompare(b[2]) || a[0].localeCompare(b[0]));
  for (let start = 0; start < records.length; start += 800) {
    const chunk = `${category}-${String(start / 800 + 1).padStart(3, '0')}.json`;
    fs.writeFileSync(path.join(outputDir, chunk), JSON.stringify(records.slice(start, start + 800)));
    chunks.push({ category, file: chunk, start, count: Math.min(800, records.length - start) });
  }
  records.forEach((r, offset) => {
    // The chunk number is deterministic and avoids duplicating full records in the index.
    const chunkNo = Math.floor(offset / 800) + 1;
    // Keep descriptions out of the index: they are fetched only with a matching card.
    const text = [r[2], r[3], r[4], r[5], r[10], r[1]].join(' ').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
    search.push([r[0], category, chunkNo, text]);
  });
}
const counts = Object.fromEntries(CATEGORIES.map(([key, label]) => [key, { label, count: byCategory.get(key).length }]));
fs.writeFileSync(path.join(outputDir, 'manifest.json'), JSON.stringify({ version: new Date().toISOString().slice(0, 10), total: seen.size, counts, chunks }));
fs.writeFileSync(path.join(outputDir, 'search-index.json'), JSON.stringify(search));
console.log(`Imported ${seen.size} listings from ${sourceRows} data rows into ${chunks.length} chunks.`);
console.log(Object.entries(counts).map(([key, value]) => `${value.label}: ${value.count}`).join('\n'));
