#!/usr/bin/env python3
"""Check each Digistore24 affiliate redirect and record whether it still resolves.

Run: python3 scripts/check-digistore-links.py

Writes data/digistore-link-status.json: { affiliate_url: {"status", "final", "alive"} }.
A link counts as broken only when it fails to resolve at all (DNS/connection/timeout)
or lands on a 404/410/451. Bot-protection responses (403/406/429) and other statuses
are treated as alive, because they open normally in a browser.
"""
import csv, json, ssl, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

SRC = 'data/digistore-products.csv'
OUT = 'data/digistore-link-status.json'
BROKEN = {404, 410, 451}
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def check(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
    try:
        with urllib.request.urlopen(req, timeout=20, context=CTX) as resp:
            return {'status': resp.status, 'final': resp.geturl(), 'alive': True}
    except urllib.error.HTTPError as e:
        return {'status': e.code, 'final': getattr(e, 'url', url), 'alive': e.code not in BROKEN}
    except Exception as e:
        return {'status': 'error', 'final': '', 'alive': False, 'error': str(e)[:120]}


def main():
    rows = list(csv.DictReader(open(SRC, encoding='utf-8-sig')))
    urls = list(dict.fromkeys(r['affiliate_url'].strip() for r in rows if r['affiliate_url'].strip()))
    print(f'Checking {len(urls)} links…')
    results = {}
    with ThreadPoolExecutor(max_workers=40) as ex:
        for url, res in zip(urls, ex.map(check, urls)):
            results[url] = res
    alive = sum(1 for r in results.values() if r['alive'])
    json.dump(results, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'{alive:,} alive, {len(results) - alive:,} broken -> {OUT}')


if __name__ == '__main__':
    start = time.time()
    main()
    print(f'done in {time.time() - start:.0f}s')
