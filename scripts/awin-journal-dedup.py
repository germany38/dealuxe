#!/usr/bin/env python3
"""Deduplicate an AWIN advertiser directory against the complete Journal.

Usage: python3 scripts/awin-journal-dedup.py advertiser-directory.csv --out data/journal-imports/<run>

Matching order: advertiserId (from affiliate links already on Journal pages),
brand names, merchant domains, then regional variants. Existing articles are
preserved, ambiguous matches and rows without usable descriptions are flagged
for review, test/inappropriate programmes are excluded, and new-brand regional
duplicates collapse to a single article. Re-running is idempotent.
"""
import argparse, csv, json, re, unicodedata, collections
from pathlib import Path

csv.field_size_limit(10**8)
ROOT = Path(__file__).resolve().parent.parent
REGIONS = ('us|usa|uk|gb|de|nl|be|fr|es|it|pl|br|se|at|ch|ie|dk|no|fi|pt|cz|sk|ro|hu|gr|bg|hr|ca|au|nz|jp|kr|cn|in|mx|ww|global|eu|bnl|dach|ireland|europe')
SENSITIVE = re.compile(r'\b(cannabis|marijuana|cbd|hemp|weed|seed ?bank|kratom|tobacco|vape|vaping|vaper|nicotine|e-?cigarette|snus|hookah|shisha|casino|kasino|betting|gambling|lottery|lotteri|loteria|bingo|poker|jackpot|keno|firearm|guns?|ammunition|ammo|weapon|knife|knives|holster|adult (?:toys?|products|novelty|dolls?|content)|escort|webcam|cam ?girl|essay (?:writing|mill)|dissertation|thesis writing|counterfeit|replica (?:goods|items|designer)|anabolic|steroids?)\b', re.I)
SENSITIVE_SUBSTR = re.compile(r'sex\s?dolls?|sexdoll|sex\s?toys?|love\s?dolls?|sexshop|sex\s?shop|sexual|sexom|porn|erotic|masturbat|dildo|bdsm|fetish|striptease|brothel|vape|lottobay|eurojackpot|glücksspi|glucksspi|cbd|smoking-hookah', re.I)


def strip_accents(s):
    return unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode()


def norm(s):
    s = strip_accents(s).lower()
    s = re.sub(r'[’\'`]', '', s)
    s = re.sub(r'[^a-z0-9]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def base_name(name):
    s = norm(name)
    return re.sub(rf'[\(\-–:\s]+({REGIONS})$', '', s).strip()


def host_of(url):
    m = re.match(r'https?://([^/]+)', (url or '').strip())
    return m.group(1).lower().removeprefix('www.') if m else ''


def journal_facts():
    pages = sorted((ROOT / 'journal').glob('*/index.html'))
    ids, domains, titles = set(), set(), {}
    for p in pages:
        src = p.read_text(encoding='utf-8', errors='ignore')
        ids.update(m.group(1) for m in re.finditer(r'awin1\.com/cread\.php\?[^"]*awinmid=(\d+)', src))
        for m in re.finditer(r'href="https?://([^/"]+)', src):
            d = m.group(1).lower()
            if 'dealuxapp.com' not in d and 'awin1.com' not in d:
                domains.add(d.removeprefix('www.'))
        m = re.search(r'<title>(.*?) — Dealux Journal</title>', src)
        if m:
            titles[p.parent.name] = m.group(1)
    return ids, domains, titles


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('directory')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()

    ids, domains, titles = journal_facts()
    title_norm = {slug: norm(t) for slug, t in titles.items()}
    title_bases = {slug: base_name(t) for slug, t in titles.items()}
    norm_values = set(title_norm.values())
    base_values = list(title_bases.values())
    slug_norms = {norm(slug.replace('-', ' ')) for slug in titles}

    rows = list(csv.DictReader(open(args.directory, encoding='utf-8-sig')))
    queue, review, excluded = [], [], []
    seen_brands = {}
    for r in rows:
        rid, name = r['advertiserId'], r['programmeName']
        nb, bb = norm(name), base_name(name)
        dom = host_of(r['displayUrl'])
        text = name + ' ' + r['descriptionShort']
        if rid in ids:
            review.append((rid, name, r['primaryRegion'], 'advertiser_id_match', ''))
        elif nb in norm_values or nb in slug_norms:
            review.append((rid, name, r['primaryRegion'], 'brand_name_match', ''))
        elif dom and dom in domains:
            review.append((rid, name, r['primaryRegion'], 'domain_match', ''))
        elif bb and len(bb) >= 4 and bb in base_values:
            review.append((rid, name, r['primaryRegion'], 'possible_regional_match', ''))
        elif bb and len(bb) >= 5 and any(b == bb or b.startswith(bb + ' ') or bb.startswith(b + ' ') for b in base_values):
            review.append((rid, name, r['primaryRegion'], 'ambiguous_partial_match', ''))
        elif r['paymentStatus'] == 'red':
            excluded.append((rid, name, 'payment_status_red'))
        elif SENSITIVE.search(text) or SENSITIVE_SUBSTR.search(text):
            excluded.append((rid, name, 'sensitive_content'))
        elif not r['descriptionShort'].strip():
            review.append((rid, name, r['primaryRegion'], 'no_description_available', ''))
        elif bb in seen_brands:
            review.append((rid, name, r['primaryRegion'], 'regional_duplicate_new_brand', seen_brands[bb]))
        else:
            seen_brands[bb] = rid
            queue.append(r)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'generation-queue.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(queue)
    with open(out / 'review-flagged.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['advertiserId', 'programmeName', 'primaryRegion', 'reason', 'detail'])
        w.writerows(review)
    with open(out / 'excluded.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['advertiserId', 'programmeName', 'reason'])
        w.writerows(excluded)
    print(f'{len(rows)} rows: {len(queue)} to generate, {len(review)} flagged for review, {len(excluded)} excluded')


if __name__ == '__main__':
    main()
