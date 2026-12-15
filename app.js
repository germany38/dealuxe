// Dealux client-side features. Everything runs in the browser: there is no
// server, account or database.
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var titleCase = function (s) { return s.replace(/-+/g, ' ').replace(/\b\w/g, function (c) { return c.toUpperCase(); }); };
  var slugify = function (s) { return s.toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '').replace(/&/g, 'and').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''); };
  var params = new URLSearchParams(location.search);
  var page = document.body.getAttribute('data-page');

  // ---- Partner logos: compact strip under the header on every page, plus
  // a larger block on the homepage. Each logo sits in its own tile so
  // neighbouring links can't be mis-clicked. ----
  var PARTNERS = [
    [['ItaliaRail', 'https://ujhjj.com/c/ca326rdm5vc0d22003ddef1cea9751/', 'italiarail.svg'],
     ['Vagamo', 'https://rthsu.com/c/0lyhuakd0ec0d22003dd6ac117ee14/', 'vagamo.svg'],
     ['Answear Ukraine', 'https://hxbok.com/c/h29o15jdr6c0d22003dda76d99edd2/', 'answear.svg'],
     ['Touch Ukraine', 'https://wbbsv.com/c/ynys1f2mjpc0d22003dd0e81904d8b/', 'touch.svg'],
     ['Intertop Ukraine', 'https://dkfrh.com/c/aaj1enr23tc0d22003ddb9f189b651/', 'intertop.svg'],
     ['Repjegy Hungary', 'https://zallj.com/c/o5xydq5rnpc0d22003dd3fe229b7dc/', 'repjegy.svg']],
    [['Whirlpool Mexico', 'https://rzekl.com/c/hkjqq2fi8qc0d22003dd82ed2bb6aa/', 'whirlpool.svg'],
     ['Budinok Igrashok', 'https://gndrz.com/c/1xuxd52d9oc0d22003dd2165fe5e9d/', 'budinok-igrashok.svg'],
     ['Redmagic', 'https://yyczo.com/c/qmttmvxh1uc0d22003dd56637026d8/', 'redmagic.svg'],
     ['Eurowings', 'https://codeaven.com/c/zrwntqeht4c0d22003dd3cffcf918a/', 'eurowings.svg'],
     ['Alibaba', 'https://rzekl.com/c/pm1aev55clc0d22003dd219aa26f6f/', 'alibaba.png'],
     ['Square', 'https://rcpsj.com/c/xmbwxznk57c0d22003ddc1c4731730/', 'square.svg']],
    [['Notta AI', 'https://ypetp.com/c/7gbdp8tyguc0d22003ddf50bb56640/', 'notta.svg'],
     ['Kicks Crew', 'https://dkfrh.com/c/mecn64hou7c0d22003dd1910db6aa6/', 'kickscrew.svg'],
     ['Geekbuying', 'https://bywiola.com/c/78tuvzaw8kc0d22003dd0267b86f6e/', 'geekbuying.svg'],
     ['Shopee Mexico', 'https://zallj.com/c/qy94wfbelwc0d22003dd6e79f7c2cd/', 'shopee.svg'],
     ['Italo Jewelry', 'https://ad.admitad.com/c/l926tcw2smc0d22003dd87e51e1a66/', 'italo-jewelry.png'],
     ['iCases Ukraine', 'https://ypetp.com/c/wqd2fqy91hc0d22003dd58f5722f30/', 'icases.svg']],
    [['Sunsky', 'https://dorinebeaumont.com/c/7npkd4cs1ic0d22003dd869a299fda/', 'sunsky.png'],
     ['DocHub', 'https://lsuix.com/c/fsbaa03yh2c0d22003dd6dd72211ce/', 'dochub.svg'],
     ['PriceTravel MX', 'https://ogsib.com/c/z4cgp2zr4dc0d22003dd309f617b02/', 'pricetravel.svg'],
     ['Samsonite MX', 'https://xmknb.com/c/cj6zaw6m9pc0d22003dda68f2598b9/', 'samsonite.svg'],
     ['TravelKing PL', 'https://vxrlm.com/c/dquwu4q32hc0d22003dd7eaf385c59/', 'travelking.svg'],
     ['ChicMe', 'https://rzekl.com/c/gf807z8tarc0d22003dd312b8f391a/', 'chicme.png']],
    [['TTGO E-bike', 'https://dkfrh.com/c/nz4081dh12c0d22003ddd0a9902774/', 'ttgo.svg'],
     ['HyperHost', 'https://rcpsj.com/c/4y24lnxl7fc0d22003dd7f67b8171e/', 'hyperhost.svg'],
     ['Govee', 'https://rthsu.com/c/yzzx0gmxy0c0d22003dd3791d3d079/', 'govee.png'],
     ['Hidemyname VPN', 'https://codeaven.com/c/d6ig17yj38c0d22003ddcfba9fca8a/', 'hidemyname.svg'],
     ['DelSol Woolworth MX', 'https://rthsu.com/c/d59il9migtc0d22003dd20bedc2379/', 'delsol-woolworth.svg'],
     ['Nubia', 'https://ziejy.com/c/lh3bbik9lyc0d22003dde62ca5e32f/', 'nubia.svg']],
    [['NordPass', 'https://rkdro.com/c/mx19yq7dtcc0d22003dd410fff306a/', 'nordpass.svg'],
     ['Vegas.com', 'https://naiawork.com/c/7z8rbci6j9c0d22003dd2a35947101/', 'vegas.svg'],
     ['Homestyler', 'https://cafxq.com/c/swlngq9rrzc0d22003dd28a65238d7/', 'homestyler.svg'],
     ['TurboVPN', 'https://grfpr.com/c/exe221unkpc0d22003ddddf84d4c0b/', 'turbovpn.png'],
     ['StyleWe', 'https://codeaven.com/c/r9ybpohdxoc0d22003dd806f4427c0/', 'stylewe.svg'],
     ['ExpressVPN', 'https://ziejy.com/c/4raik6r0sqc0d22003dd954d043f6e/', 'expressvpn.svg']],
    [['JustFashionNow', 'https://rzekl.com/c/kmcoj56juvc0d22003dd608cdf386b/', 'justfashionnow.png'],
     ['Ticombo', 'https://zmgig.com/c/hn23xca4o8c0d22003ddbcf92d8d7a/', 'ticombo.svg'],
     ['NAGA', 'https://cafxq.com/c/xeokmvvyj1c0d22003dd95dffe8bc5/', 'naga.svg'],
     ['Noracora', 'https://qwpeg.com/c/of8pqgktr2c0d22003ddc8dbeb8f0d/', 'noracora.png'],
     ['Gshopper', 'https://bywiola.com/c/nx2yncwth6c0d22003ddd497214fca/', 'gshopper.svg']],
    [['ASAP Tickets', 'https://yknhc.com/c/lv8vbf9a4ec0d22003ddf5f67e30af/', 'asaptickets.svg'],
     ['Fiverr', 'https://twnfz.com/c/oqcmadzidpc0d22003ddacbbb3152e/', 'fiverr.svg'],
     ['italki', 'https://xcdus.com/c/cp8w1bohgmc0d22003dd0dfa1a7923/', 'italki.svg'],
     ['Wondershare', 'https://kjuzv.com/c/8u3trxihmwc0d22003ddef655e4ac9/', 'wondershare.svg'],
     ['Cheapvuelos', 'https://yknhc.com/c/cmazc4pm8oc0d22003ddce5f810ebf/', 'cheapvuelos.svg'],
     ['Tiqets', 'https://ad.admitad.com/c/rq0x895xioc0d22003dd0a1126e84f/', 'tiqets.svg']],
    [['Multilogin', 'https://kpwfp.com/c/jcy22p74gec0d22003dd40e692d5b7/', 'multilogin.svg'],
     ['Spartoo', 'https://tsygg.com/c/hhw513jc2uc0d22003dd266cbebcee/', 'spartoo.svg'],
     ['HoraCredit', 'https://rzekl.com/c/hnimhgl6y7c0d22003dd527fa9a677/', 'horacredit.svg'],
     ['PureVPN', 'https://plrvq.com/c/ayvzzawv40c0d22003dddd63dd688c/', 'purevpn.svg'],
     ['Corsair', 'https://ntzgd.com/c/hpl2levo9fc0d22003dd45cfa0a3aa/', 'corsair.svg'],
     ['Thordata', 'https://heqgr.com/c/io8l389mo3c0d22003ddfe5733b304/', 'thordata.svg']],
    [['Qustodio', 'https://zejcl.com/c/zgsaevrb3ac0d22003dd2411861ed1/', 'qustodio.svg'],
     ['Camp David', 'https://xqjeo.com/c/t39rzrme55c0d22003dd5474323be3/', 'camp-david.svg'],
     ['ZenHotels', 'https://qwpeg.com/c/qpi6kwbvr0c0d22003dd2f6f9b0ac2/', 'zenhotels.svg'],
     ['Skylux Travel', 'https://bednari.com/c/xe662ka26wc0d22003dd7fc733cd6a/', 'skylux.svg'],
     ['Vodafone CZ', 'https://flcoz.com/c/7v9ajpmwz2c0d22003dd14b1736132/', 'vodafone.svg'],
     ['PDFFiller', 'https://bednari.com/c/ml1y8ck0k7c0d22003ddab072b2ee3/', 'pdffiller.svg'],
     ['Chicco', 'https://dorinebeaumont.com/c/407f9c2a7ac0d22003dd1fffad291b/', 'chicco.svg']]
  ];
  // Displayed in rows of 12; extras start their own row.
  var ALL_PARTNERS = [].concat.apply([], PARTNERS), PARTNER_ROWS = [];
  for (var pi = 0; pi < ALL_PARTNERS.length; pi += 12) PARTNER_ROWS.push(ALL_PARTNERS.slice(pi, pi + 12));
  function partnerRows() {
    return PARTNER_ROWS.filter(function (row) { return row.length; }).map(function (row) {
      return '<div class="partner-row">' + row.map(function (p) {
        return '<a class="partner-tile" href="' + esc(p[1]) + '" target="_blank" rel="sponsored noopener" title="' + esc(p[0]) + '">' +
          '<img src="/assets/partners/' + p[2] + '" alt="' + esc(p[0]) + '" loading="lazy" decoding="async"></a>';
      }).join('') + '</div>';
    }).join('');
  }
  var siteHeader = $('.site-header');
  var strip = '<nav class="partner-strip" aria-label="Partner deals"><div class="wrap">' + partnerRows() + '</div></nav>';
  if (siteHeader) siteHeader.insertAdjacentHTML('afterend', strip);
  else document.body.insertAdjacentHTML('afterbegin', strip);

  // ---- Partner site: Teachers Pay Teachers card, pinned top-left on wide
  // screens and shown as a slim banner under the header on narrow ones. ----
  $('.partner-strip').insertAdjacentHTML('afterend',
    '<aside class="tpt-side" aria-label="Partner site">' +
      '<span class="eyebrow">Partner site</span>' +
      '<strong>Teachers Pay Teachers</strong>' +
      '<p class="muted">Classroom-ready lessons, worksheets and activities from The Teacher Storefront.</p>' +
      '<a class="btn btn-gold" href="https://www.teacherspayteachers.com/store/the-teacher-storefront" target="_blank" rel="noopener">Visit the store</a>' +
    '</aside>');
  $$('[data-partner-logos]').forEach(function (el) { el.innerHTML = partnerRows(); });

  // ---- Shared incremental result rendering ----
  function paginate(items, render, container, more, count, label, size, initial) {
    var shown = 0, step = initial || size;
    container.innerHTML = '';
    count.textContent = items.length.toLocaleString() + ' ' + label;
    function next() {
      container.insertAdjacentHTML('beforeend', items.slice(shown, shown + step).map(render).join(''));
      shown += step; step = size;
      more.classList.toggle('hidden', shown >= items.length);
      fillImages(container);
    }
    more.onclick = next;
    next();
  }
  // ---- Product photos: static slug -> URL shards built by scripts/build.mjs ----
  var IMG_SHARDS = 64, shards = {};
  function shardOf(slug) { var h = 5381; for (var i = 0; i < slug.length; i++) h = ((h * 33) ^ slug.charCodeAt(i)) >>> 0; return h % IMG_SHARDS; }
  // Product record: [name, price, currency, brand, image, affiliate link]
  // awin- slugs resolve through the Awin overlays (awin2 holds the newest
  // imports and wins over awin), everything else through the legacy shards.
  function detailsFor(slug) {
    var n = shardOf(slug);
    function load(path) {
      shards[path] = shards[path] || fetch('/data/' + path + '.json').then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; });
      return shards[path];
    }
    function legacy() { return load('img/' + n).then(function (map) { return map[slug] || ['', '', '', '', '', '']; }); }
    if (slug.indexOf('awin-') !== 0) return legacy();
    return load('awin2/' + n).then(function (map) {
      if (map[slug]) return map[slug];
      return load('awin/' + n).then(function (map) { return map[slug] || legacy(); });
    });
  }
  function money(price, currency) {
    if (!price) return '';
    try { return Number(price).toLocaleString('en-US', { style: 'currency', currency: currency || 'USD' }); } catch (e) { return price + ' ' + (currency || ''); }
  }
  function fillImages(root) {
    $$('img[data-img-slug]', root).forEach(function (img) {
      var slug = img.getAttribute('data-img-slug');
      img.removeAttribute('data-img-slug');
      var card = img.closest('.product-card');
      detailsFor(slug).then(function (d) {
        if (card) {
          if (d[0]) $('h3', card).textContent = d[0];
          var meta = $('.muted', card);
          if (meta && (d[1] || d[3])) meta.textContent = [money(d[1], d[2]), d[3]].filter(Boolean).join(' · ');
        }
        if (!d[4]) return;
        img.onerror = function () { img.parentNode.classList.remove('has-img'); img.remove(); };
        img.src = d[4];
        img.parentNode.classList.add('has-img');
      });
    });
  }
  var tokens = function (q) { return slugify(q || '').split('-').filter(Boolean); };

  // ---- Shop: client-side search over the static product index ----
  var productsPromise;
  function loadProducts() {
    productsPromise = productsPromise || fetch('/data/products.txt').then(function (r) { return r.text(); }).then(function (t) { return t.split('\n').filter(Boolean); });
    return productsPromise;
  }
  var brandsPromise;
  function loadBrands() {
    brandsPromise = brandsPromise || fetch('/data/brands.json').then(function (r) { return r.json(); }).then(function (list) {
      return list.map(function (b) { return { name: b[0], link: b[1], slug: slugify(b[0]) }; }).sort(function (a, b) { return b.slug.length - a.slug.length; });
    });
    return brandsPromise;
  }
  // Brand slug -> [journal article slug, exclusive PDF category, PDF label,
  // brand affiliate link]. Built by scripts/shop_brand_ctas.py so shop pages
  // can link the brand's Journal guide, its own affiliate link and its most
  // applicable Exclusive PDF download without rewriting static pages.
  var brandShopPromise;
  function loadBrandShop() {
    brandShopPromise = brandShopPromise || fetch('/data/brand-shop.json').then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; });
    return brandShopPromise;
  }
  function brandCta(name, entry) {
    var buttons = '';
    if (entry[0]) buttons += '<a class="btn btn-dark" href="/journal/' + encodeURIComponent(entry[0]) + '/">Read our ' + esc(name) + ' guide →</a>';
    if (entry[3]) buttons += '<a class="btn btn-gold" href="' + esc(entry[3]) + '" target="_blank" rel="sponsored nofollow noopener">Visit ' + esc(name) + ' →</a>';
    if (entry[1]) buttons += '<a class="btn btn-gold" href="/exclusive/?category=' + encodeURIComponent(entry[1]) + '">Get the ' + esc(entry[2]) + ' PDF →</a>';
    return buttons ? '<div class="dx-brand-cta dx-cta-top">' + buttons + '</div>' : '';
  }

  if (page === 'shop') {
    var results = $('[data-results]');
    var form = $('[data-search-form]');
    var keywords = (results.getAttribute('data-keywords') || '').split(' ').filter(Boolean);
    // Brand, type and department pages ship their own product list.
    var listUrl = results.getAttribute('data-list');
    var source = listUrl ? fetch(listUrl).then(function (r) { return r.json(); }) : null;
    form.q.value = params.get('q') || '';
    // Brand landing pages: the brand's Journal guide sits on top of its own
    // affiliate outbound link and the most applicable Exclusive PDF download.
    var brandMatch = (listUrl || '').match(/brand-([a-z0-9-]+)\.json/);
    if (brandMatch) {
      loadBrandShop().then(function (map) {
        var entry = map[brandMatch[1]];
        var brandForm = $('.filter-bar');
        if (!entry || !brandForm || $('.dx-brand-cta', brandForm.parentNode)) return;
        var buttons = brandCta(titleCase(brandMatch[1].replace(/-/g, ' ')), entry);
        if (buttons) brandForm.insertAdjacentHTML('beforebegin', buttons);
      });
    }
    var run = function () {
      (source || loadProducts()).then(function (all) {
        var q = tokens(form.q.value);
        var items = all.filter(function (slug) {
          var parts = slug.split('-');
          if (keywords.length && !keywords.some(function (k) { return parts.some(function (p) { return p.indexOf(k) === 0; }); })) return false;
          return q.every(function (w) { return slug.indexOf(w) !== -1; });
        });
        paginate(items, function (slug) {
          return '<a class="card product-card" href="/shop/' + encodeURIComponent(slug) + '"><span class="product-thumb"><img data-img-slug="' + esc(slug) + '" loading="lazy" referrerpolicy="no-referrer" alt=""></span><h3>' + esc(titleCase(slug)) + '</h3><span class="muted">View product →</span></a>';
        }, results, $('[data-load-more]'), $('[data-result-count]'), 'products', 60);
      });
    };
    form.addEventListener('submit', function (e) { e.preventDefault(); run(); });
    form.q.addEventListener('input', function () { clearTimeout(run.t); run.t = setTimeout(run, 200); });
    run();
  }

  if (page === 'product') {
    var pathSlug = location.pathname.match(/^\/shop\/([^\/]+)\/?$/);
    var slug = params.get('p') || (pathSlug && pathSlug[1] !== 'product' ? decodeURIComponent(pathSlug[1]) : '');
    var name = titleCase(slug) || 'Product not found';
    document.title = name + ' — Dealux';
    $('[data-product-name]').textContent = name;
    $('[data-product] img[data-img-slug]').setAttribute('data-img-slug', slug);
    fillImages($('[data-product]'));
    var link = $('[data-product-link]');
    var record = [];
    detailsFor(slug).then(function (d) {
      record = d;
      if (d[0]) { $('[data-product-name]').textContent = d[0]; document.title = d[0] + ' — Dealux'; }
      $('[data-product-brand]').textContent = [money(d[1], d[2]), d[3] && 'by ' + d[3]].filter(Boolean).join(' · ');
      if (d[5]) {
        link.href = d[5];
        link.setAttribute('rel', 'sponsored noopener');
        link.textContent = 'Buy at ' + (d[3] || 'the store') + ' →';
        return;
      }
      // No stored product link: fall back to the brand's own affiliate link.
      return loadBrands().then(function (brands) {
        var key = slugify(d[3] || '');
        var brand = brands.filter(function (b) { return b.slug && (b.slug === key || slug === b.slug || slug.indexOf(b.slug + '-') === 0); })[0];
        if (brand) {
          if (!d[3]) $('[data-product-brand]').textContent = 'by ' + brand.name;
          link.href = brand.link;
          link.textContent = 'Shop at ' + brand.name + ' →';
        } else {
          link.href = '/brands/';
          link.removeAttribute('target');
          link.textContent = 'Browse our brands →';
        }
      });
    }).then(function () {
      link.classList.remove('hidden');
      // The brand's Journal guide sits on top of the brand's own affiliate
      // outbound link, with the most applicable Exclusive PDF underneath.
      loadBrandShop().then(function (map) {
        var entry = map[slugify(record[3] || '')];
        if (!entry) return;
        if (entry[0]) link.insertAdjacentHTML('beforebegin',
          '<a class="btn btn-dark" href="/journal/' + encodeURIComponent(entry[0]) + '/">Read our ' + esc(record[3]) + ' guide →</a>');
        if (entry[1]) link.insertAdjacentHTML('afterend',
          '<a class="btn btn-gold" href="/exclusive/?category=' + encodeURIComponent(entry[1]) + '">Get the ' + esc(entry[2]) + ' PDF →</a>');
      });
    });
  }

  // ---- Brand directory: filter the pre-rendered list ----
  if (page === 'brands') {
    var bf = $('[data-brand-filter]');
    var rows = $$('.brand-list li');
    var filterBrands = function () {
      var q = bf.q.value.trim().toLowerCase(), c = bf.category ? bf.category.value : '', n = 0;
      rows.forEach(function (li) {
        var ok = (!q || li.getAttribute('data-name').indexOf(q) !== -1) && (!c || li.getAttribute('data-category') === c);
        li.hidden = !ok; if (ok) n++;
      });
      $('[data-result-count]').textContent = n.toLocaleString() + ' brands';
    };
    bf.addEventListener('input', filterBrands);
    bf.addEventListener('submit', function (e) { e.preventDefault(); });
  }

  // ---- Journal: client-side search over the static article index ----
  if (page === 'journal') {
    var jf = $('[data-search-form]');
    var jr = $('[data-results]');
    jf.q.value = params.get('q') || '';
    jf.topic.value = params.get('topic') || '';
    var posts;
    var runJournal = function (initial) {
      (posts ? Promise.resolve(posts) : fetch('/data/journal.json').then(function (r) { return r.json(); })).then(function (list) {
        posts = list;
        var q = jf.q.value.trim().toLowerCase(), topic = jf.topic.value;
        var items = list.filter(function (p) { return (!topic || p[2] === topic) && (!q || p[1].toLowerCase().indexOf(q) !== -1); });
        paginate(items, function (p) {
          return '<a class="card post-card" href="/journal/' + p[0] + '/">' + (p[4] ? '<img loading="lazy" src="' + esc(p[4]) + '" alt="">' : '') +
            '<span class="eyebrow">' + esc(titleCase(p[2] || 'journal')) + ' · ' + p[3] + '</span><h3>' + esc(p[1]) + '</h3></a>';
        }, jr, $('[data-load-more]'), $('[data-result-count]'), 'articles', 24, initial);
      });
    };
    jf.addEventListener('input', function () { clearTimeout(runJournal.t); runJournal.t = setTimeout(function () { runJournal(); }, 150); });
    jf.addEventListener('submit', function (e) { e.preventDefault(); runJournal(); });
    $('[data-load-more]').onclick = function () { runJournal(48); };
    if (jf.q.value || jf.topic.value) runJournal();
  }
})();

// === ZYNTENT INTENT MONETIZATION PIPELINE ===
(function() {
    "use strict";

    // 1. Instantly parse out the "q" search variable from the browser window's URL path
    const urlParams = new URLSearchParams(window.location.search);
    let searchKeyword = urlParams.get('q') || ''; 

    // Fallback strategy: If no active query string is passed, extract the document title 
    // and strip away the brand suffix to use as a primary keyword fallback query context
    if (!searchKeyword) {
        searchKeyword = document.title.replace(/\s*[-|•]\s*Dealux.*/gi, '').trim();
    }

    // 2. Pre-assemble the structural layout container globally so it is immediately initialized
    const zyntentContainer = document.createElement('div');
    zyntentContainer.className = 'zyntent-holder';
    zyntentContainer.style.cssText = 'width: 100%; min-height: 350px; padding: 20px; box-sizing: border-box; background: #ffffff;';

    // Build a high-contrast dark heading to maximize scannability inside our clean white modal layout
    const heading = document.createElement('h3');
    heading.innerText = '🌐 More Deals Around the Web';
    heading.style.cssText = 'font-family: inherit; font-size: 1.4rem; font-weight: bold; margin-bottom: 20px; color: #111111; margin-top: 0; display: block;';
    zyntentContainer.appendChild(heading);

    // Create the clean placeholder target element for Zyntent's widget engine to anchor onto
    const widgetTarget = document.createElement('div');
    widgetTarget.id = 'zyntent-widget-target';
    zyntentContainer.appendChild(widgetTarget);

    // 3. Programmatically generate and preload the Zyntent script engine directly to the page head
    const zyntentScript = document.createElement('script');
    zyntentScript.src = "https://zyntent.ai";
    zyntentScript.setAttribute('data-widget-id', 'fdd7a0e2-d595-4cad-b61a-00f101617262');
    zyntentScript.setAttribute('data-channel-id', 'dff4832a-60b6-46cc-8792-b6d544f0c361');
    
    // Explicit Intent Injection: Force pass our extracted text keyword parameter directly into the ad engine
    if (searchKeyword) {
        zyntentScript.setAttribute('data-query', searchKeyword);
    }
    
    zyntentScript.async = true;
    document.head.appendChild(zyntentScript);

    // 4. Secure mounting logic executed when our global gold header navigation button is triggered
    window.openZyntentPopup = function(panelContentElement) {
        if (!panelContentElement) return;

        // Ensure the global preloaded UI container mounts seamlessly inside the white modal area
        if (!panelContentElement.querySelector('.zyntent-holder')) {
            panelContentElement.appendChild(zyntentContainer);
        }
        
        // Activate visual modal animations while strictly preserving all original overlay close bindings
        const globalPanel = panelContentElement.closest('.popup-panel') || panelContentElement.parentElement;
        if (globalPanel) {
            globalPanel.classList.add('is-open');
        }
    };
})();
// === END OF ZYNTENT MONETIZATION PIPELINE ===

// === DEALUX SITE-WIDE PROMO SIDEBAR + AWIN TRACKING ===
// One shared script keeps this on every page without editing thousands of HTML
// files (which is what made earlier changes too large to review). The sidebar
// renders as a fixed compact column on wide screens and as an inline block on
// narrow ones, mirroring the Teachers Pay Teachers card above.
(function () {
  'use strict';

  // Awin publisher click-tracking tag (publisher 2893129).
  if (!document.querySelector('script[src*="dwin2.com/pub.2893129"]')) {
    var tracking = document.createElement('script');
    tracking.src = 'https://www.dwin2.com/pub.2893129.min.js';
    tracking.async = true;
    tracking.setAttribute('data-cfasync', 'false');
    document.head.appendChild(tracking);
  }

  // Promo cards shown in the compact sidebar on every page.
  var PROMOS = [
    '<div class="card promo-card side-banner dx-promo dx-promo-travel">' +
      '<a href="https://atlas.hellosafe.com/r/bhwb33c6" style="display:inline-block;padding:12px 22px;background:#563bff;color:#ffffff;border-radius:10px;text-decoration:none;font-weight:600;font-family:sans-serif">' +
      '\u2708\ufe0f Travel insurance: find the best cover at the best price (free quote)</a></div>',
    '<div class="card promo-card side-banner dx-promo">' +
      '<span class="eyebrow">AppSumo \u00b7 Creators</span>' +
      '<h3>Publish your product, earn $50</h3>' +
      '<p class="muted">List your software on AppSumo and get paid to reach a ready-to-buy audience.</p>' +
      '<a class="btn btn-gold" href="https://appsumo.8odi.net/POy3aj" target="_blank" rel="sponsored noopener">Start on AppSumo \u2192</a></div>',
    '<div class="card promo-card side-banner dx-promo">' +
      '<span class="eyebrow">Brilliant \u00b7 Learn</span>' +
      '<h3>Brilliant \u2014 Learning App Free Trial</h3>' +
      '<p class="muted">Sharpen your maths, data and computer-science skills with short interactive lessons.</p>' +
      '<a class="btn btn-gold" href="https://brilliant.sjv.io/EEoe5P" target="_blank" rel="sponsored noopener">Try Brilliant free \u2192</a></div>',
    '<div class="card promo-card side-banner dx-promo">' +
      '<span class="eyebrow">Freecash \u00b7 Rewards</span>' +
      '<h3>Get a $5 welcome gift</h3>' +
      '<p class="muted">Play games and complete offers to earn cash and gift cards with Freecash.</p>' +
      '<a class="btn btn-gold" href="https://freecash.pxf.io/QjYkW6" target="_blank" rel="sponsored noopener">Claim $5 on Freecash \u2192</a></div>',
    '<div class="card promo-card side-banner dx-promo">' +
      '<span class="eyebrow">Klover \u00b7 Cash perks</span>' +
      '<h3>Connect your bank to unlock your bonus</h3>' +
      '<p class="muted">Link your bank account to access the cash rewards and perks Klover offers.</p>' +
      '<a class="btn btn-gold" href="https://klover.pxf.io/xLoQG1" target="_blank" rel="sponsored noopener">Get your Klover bonus \u2192</a></div>'
  ];

  var aside = document.createElement('aside');
  aside.className = 'dx-promo-side';
  aside.setAttribute('aria-label', 'Partner offers');
  aside.innerHTML = PROMOS.join('');

  var anchor = document.querySelector('.partner-strip');
  if (anchor) anchor.insertAdjacentElement('afterend', aside);
  else {
    var header = document.querySelector('.site-header');
    if (header) header.insertAdjacentElement('afterend', aside);
    else document.body.insertBefore(aside, document.body.firstChild);
  }
})();
// === END OF DEALUX SITE-WIDE PROMO SIDEBAR ===

// Keep the new travel desk visible in the existing shared navigation without
// duplicating edits across the site's many generated/static HTML pages.
(function () {
  var navs = document.querySelectorAll('.main-nav');
  Array.prototype.forEach.call(navs, function (nav) {
    if (!nav.querySelector('a[href="/travel/"]')) {
      var link = document.createElement('a'); link.href = '/travel/'; link.textContent = 'Travel';
      nav.insertBefore(link, nav.firstElementChild);
    }
  });
  if (document.body.getAttribute('data-page') === 'brands') {
    var heading = document.querySelector('main h1');
    if (heading) {
      var section = document.createElement('section');
      section.className = 'card dx-travel-crosslink';
      section.innerHTML = '<span class="eyebrow">Travel partners</span><h2>Compare the practical parts of a trip</h2><p class="muted">Airport transfers, eSIMs, stays, parking and experiences from Dealux travel partners.</p><a class="btn btn-gold" href="/travel/">Browse travel listings →</a>';
      heading.insertAdjacentElement('afterend', section);
    }
  }
})();

// === DEALUX TRAVEL DESK ===
(function () {
  'use strict';
  if (document.body.getAttribute('data-page') !== 'travel') return;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var money = function (p, c) { if (p === '' || p == null) return ''; try { return Number(p).toLocaleString('en-US', { style: 'currency', currency: c || 'USD' }); } catch (e) { return p + ' ' + c; } };
  var cats = [['', 'All travel'], ['airport-transfers', 'Airport Transfers'], ['travel-esims', 'Travel eSIMs'], ['vacation-rentals', 'Vacation Rentals'], ['tours-experiences', 'Tours & Experiences'], ['safaris-adventures', 'Safaris & Adventures'], ['airport-parking', 'Airport Parking'], ['accessible-transportation', 'Accessible Transportation']];
  var advertisers = ['Airport Transfer Portal', 'eSIMania.com - Buy eSIM for International Travel', 'Plan B Rentals', 'Booking Radar', 'Compare Parking Prices UK', 'AML Travel and Tours', 'Cloud of Goods US', 'Turnaa eSIM', 'Willow Parking Ltd'];
  var form = $('[data-travel-form]'), results = $('[data-travel-results]'), count = $('[data-travel-count]'), more = $('[data-travel-more]'), empty = $('[data-travel-empty]'), indexPromise, records = {}, current = [], shown = 0, pageSize = 24;
  function loadIndex() { return indexPromise || (indexPromise = fetch('/data/travel/search-index.json').then(function (r) { return r.json(); })); }
  function loadChunks(items) {
    var wanted = {}, jobs = [];
    items.forEach(function (item) { var key = item[1] + '-' + String(item[2]).padStart(3, '0'); if (!wanted[key]) { wanted[key] = 1; jobs.push(fetch('/data/travel/' + key + '.json').then(function (r) { return r.json(); }).then(function (list) { list.forEach(function (v) { records[v[0]] = { id: v[0], category: v[1], name: v[2], advertiser: v[3], destination: v[4], route: v[5], description: v[6], price: v[7], currency: v[8], image: v[9], vehicle: v[10], link: v[11] }; }); })); } });
    return Promise.all(jobs);
  }
  function setupOptions(index) {
    var a = $('[data-travel-advertisers]'); advertisers.forEach(function (name) { a.insertAdjacentHTML('beforeend', '<option>' + esc(name) + '</option>'); });
    ['USD', 'GBP', 'EUR'].forEach(function (currency) { $('[data-travel-currencies]').insertAdjacentHTML('beforeend', '<option>' + currency + '</option>'); });
    var catsEl = $('[data-travel-categories]'); cats.forEach(function (c) { catsEl.insertAdjacentHTML('beforeend', '<button type="button" data-category="' + c[0] + '" aria-pressed="' + (!c[0] ? 'true' : 'false') + '">' + c[1] + '</button>'); });
    catsEl.addEventListener('click', function (e) { if (!e.target.matches('button')) return; form.category = e.target.getAttribute('data-category'); Array.prototype.forEach.call(catsEl.children, function (b) { b.setAttribute('aria-pressed', b === e.target ? 'true' : 'false'); }); run(); });
  }
  function card(r) {
    var price = r.price ? money(r.price, r.currency) : 'View available stays';
    var label = r.category === 'travel-esims' ? 'Get eSIM' : r.category === 'vacation-rentals' ? 'View stays' : r.category === 'airport-parking' ? 'View parking' : r.category === 'accessible-transportation' ? 'View rental' : r.category === 'tours-experiences' || r.category === 'safaris-adventures' ? 'View experience' : 'Book now';
    var media = r.image ? '<span class="travel-card-media"><img loading="lazy" decoding="async" src="' + esc(r.image) + '" alt="" referrerpolicy="no-referrer" onerror="this.parentNode.remove()"></span>' : '';
    return '<article class="card travel-card">' + media + '<div class="travel-card-body"><span class="eyebrow">' + esc(r.advertiser) + '</span>' + (r.route ? '<div class="travel-card-route">' + esc(r.route) + '</div>' : '') + '<h3>' + esc(r.name) + '</h3><p class="travel-card-desc">' + esc(r.description) + '</p><div class="travel-card-meta">' + (r.destination ? '<span>' + esc(r.destination) + '</span>' : '') + (r.vehicle ? '<span>' + esc(r.vehicle) + '</span>' : '') + '</div><div class="travel-card-actions"><strong class="travel-card-price">' + esc(price) + '</strong><a class="btn btn-gold" href="' + esc(r.link) + '" target="_blank" rel="sponsored nofollow noopener">' + label + ' →</a></div></div></article>';
  }
  function readFilters() { return { q: (form.q.value || '').toLowerCase().trim().split(/\s+/).filter(Boolean), category: form.category || '', advertiser: form.advertiser.value, vehicle: form.vehicle.value.toLowerCase(), currency: form.currency.value, min: Number(form.min.value), max: Number(form.max.value), sort: form.sort.value }; }
  function run() {
    var f = readFilters();
    loadIndex().then(function (index) {
      var matches = index.filter(function (item) { return (!f.category || item[1] === f.category) && (!f.advertiser || item[3].indexOf(f.advertiser.toLowerCase()) !== -1) && f.q.every(function (word) { return item[3].indexOf(word) !== -1; }); });
      count.textContent = matches.length.toLocaleString() + ' listings';
      var note = $('[data-route-note]'); note.classList.toggle('hidden', f.category !== 'airport-transfers');
      // Keep the default browse light. A query or filter narrows the chunk set before details load.
      var limited = matches.slice(0, 480);
      loadChunks(limited).then(function () {
        var items = limited.map(function (item) { return records[item[0]]; }).filter(Boolean).filter(function (r) { return (!f.vehicle || (r.vehicle || '').toLowerCase() === f.vehicle) && (!f.currency || r.currency === f.currency) && (!f.min || (Number(r.price) || 0) >= f.min) && (!f.max || (Number(r.price) || 0) <= f.max); });
        if (f.sort === 'name') items.sort(function (a, b) { return a.name.localeCompare(b.name); });
        if (f.sort === 'price-asc' || f.sort === 'price-desc') items.sort(function (a, b) { if (a.currency !== b.currency) return a.currency.localeCompare(b.currency); var delta = (Number(a.price) || Infinity) - (Number(b.price) || Infinity); return f.sort === 'price-desc' ? -delta : delta; });
        current = items; shown = 0; results.innerHTML = ''; empty.classList.toggle('hidden', !items.length); more.classList.toggle('hidden', !items.length); renderMore();
        var vehicles = {}; items.forEach(function (r) { if (r.vehicle) vehicles[r.vehicle] = 1; });
        var vehicleSelect = $('[data-travel-vehicles]'), selected = vehicleSelect.value; vehicleSelect.innerHTML = '<option value="">All types</option>' + Object.keys(vehicles).sort().map(function (v) { return '<option>' + esc(v) + '</option>'; }).join(''); vehicleSelect.value = selected;
      });
    }).catch(function () { count.textContent = 'Travel listings are temporarily unavailable.'; });
  }
  function renderMore() { results.insertAdjacentHTML('beforeend', current.slice(shown, shown + pageSize).map(card).join('')); shown += pageSize; more.classList.toggle('hidden', shown >= current.length); }
  form.category = '';
  loadIndex().then(setupOptions).then(run);
  form.addEventListener('submit', function (e) { e.preventDefault(); run(); });
  form.addEventListener('input', function () { clearTimeout(form._timer); form._timer = setTimeout(run, 180); });
  $('[data-travel-more]').addEventListener('click', renderMore);
  $('[data-travel-reset]').addEventListener('click', function () { form.reset(); form.category = ''; Array.prototype.forEach.call($('[data-travel-categories]').children, function (b, i) { b.setAttribute('aria-pressed', i === 0 ? 'true' : 'false'); }); run(); });
})();
