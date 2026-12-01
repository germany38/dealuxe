#!/usr/bin/env python3
"""Collect an image for as many Digistore24 products as possible.

Run: python3 scripts/fetch-digistore-images.py

Two sources are used:
  * the Open Graph / Twitter image of each offer's landing page (where it exposes one), and
  * the images attached to the pins on the two Pinterest boards.

Outputs:
  data/digistore-images.json      { affiliate_url: image_url }  from offer pages
  data/digistore-pins.json        [{board, title, image}]       pins, with images merged in
Offer pages that block bots or ship no social image simply get no entry; the builder
falls back to a branded category cover for those.
"""
import html, json, re, ssl, urllib.request
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET

PROD = 'data/digistore-products.csv'
STATUS = 'data/digistore-link-status.json'
OUT = 'data/digistore-images.json'
PINS = 'data/digistore-pins.json'
BOARDS = {'digistore-must-haves': 'https://www.pinterest.com/SMlux673821/digistore-must-haves.rss',
          'ebooks': 'https://www.pinterest.com/SMlux673821/ebooks.rss'}
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
BAD = re.compile(r'logo|favicon|sprite|placeholder|/cdn-cgi/|pixel|1x1|spacer', re.I)
OG_PATTERNS = [
    r'<meta[^>]+property=["\']og:image:secure_url["\'][^>]+content=["\']([^"\']+)',
    r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)',
    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image',
    r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)',
]


def fetch(url, limit=400000):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en'})
    with urllib.request.urlopen(req, timeout=20, context=CTX) as r:
        return r.read(limit).decode('utf-8', 'ignore')


def offer_image(url):
    try:
        page = fetch(url)
    except Exception:
        return None
    for pat in OG_PATTERNS:
        m = re.search(pat, page, re.I)
        if m:
            img = html.unescape(m.group(1)).strip()
            if img.startswith('//'):
                img = 'https:' + img
            if img.startswith('http') and not BAD.search(img):
                return img
    return None


def pin_images():
    pins = []
    for board, url in BOARDS.items():
        try:
            root = ET.fromstring(fetch(url, 200000))
        except Exception:
            continue
        for it in root.find('channel').findall('item'):
            title = html.unescape(it.findtext('title') or '').strip()
            desc = it.findtext('description') or ''
            m = re.search(r'<img[^>]+src=["\']([^"\']+)', desc)
            image = html.unescape(m.group(1)) if m else ''
            if title:
                pins.append({'board': board, 'title': title, 'image': image})
    return pins


def main():
    import csv
    status = json.load(open(STATUS, encoding='utf-8'))
    rows = list(csv.DictReader(open(PROD, encoding='utf-8-sig')))
    targets = []
    for r in rows:
        u = r['affiliate_url'].strip()
        st = status.get(u)
        if not st or not st.get('alive'):
            continue
        final = st.get('final') or u
        if 'checkout-ds24.com/redir' in final:
            final = u  # blocked before redirecting; nothing to scrape
        if 'checkout-ds24.com/redir' in final:
            continue
        targets.append((u, final))
    print(f'Looking for offer images on {len(targets)} pages…')
    images = {}
    with ThreadPoolExecutor(max_workers=32) as ex:
        for (u, _), img in zip(targets, ex.map(lambda t: offer_image(t[1]), targets)):
            if img:
                images[u] = img
    json.dump(images, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'{len(images)} offer images -> {OUT}')

    pins = pin_images()
    json.dump(pins, open(PINS, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    withimg = sum(1 for p in pins if p.get('image'))
    print(f'{len(pins)} pins ({withimg} with images) -> {PINS}')


if __name__ == '__main__':
    main()
