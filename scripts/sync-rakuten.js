import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

/**
 * Rakuten Advertising API Sync Script
 *
 * Manual, build-time sync script (not a runtime Netlify Function) that:
 * 1. Authenticates with Rakuten Advertising API via OAuth2
 * 2. Retrieves joined brands and their mid IDs
 * 3. Fetches fashion/apparel products (max 18,000) with rate limiting (<100 req/min)
 * 4. Pulls active coupons and deals
 * 5. Integrates into Dealux's existing catalog structure
 *
 * Usage: node scripts/sync-rakuten.js
 * Requires env: RAKUTEN_CLIENT_ID, RAKUTEN_CLIENT_SECRET, RAKUTEN_SID (optional)
 * Demo mode: DEMO_MODE=true node scripts/sync-rakuten.js
 */

// Configuration
const RAKUTEN_CLIENT_ID = process.env.RAKUTEN_CLIENT_ID;
const RAKUTEN_CLIENT_SECRET = process.env.RAKUTEN_CLIENT_SECRET;
const RAKUTEN_SID = process.env.RAKUTEN_SID || '4699838';

// Rakuten Advertising API endpoints
const BASE_URL = 'https://api.rakuten.com';
const API_VERSION = 'v1';
const RATE_LIMIT_REQ_PER_MIN = 100;
const REQUEST_DELAY = (60 * 1000) / RATE_LIMIT_REQ_PER_MIN; // ~600ms per request
const PRODUCT_CAP = 18000;
const PRODUCTS_PER_PAGE = 100;
const MAX_PAGES_PER_MID = 10;

// Demo mode (set via env or for testing)
const DEMO_MODE = process.env.DEMO_MODE === 'true';

// Demo sample brands
const DEMO_BRANDS = [
  { mid: '1001', name: 'Fashion Brand A', category: 'Fashion' },
  { mid: '1002', name: 'Fashion Brand B', category: 'Fashion' },
  { mid: '1003', name: 'Shoe Store Pro', category: 'Footwear' },
];

// Demo sample products
const DEMO_PRODUCTS_TEMPLATE = [
  {
    productname: 'Premium Cotton T-Shirt - Classic White',
    price: '45.00',
    saleprice: '29.99',
    sku: 'TSHIRT-WHITE-001',
    upccode: '0028349020',
    department: 'Clothing & Apparel',
    description: 'High-quality, breathable cotton t-shirt perfect for everyday wear',
    currency: 'USD'
  },
  {
    productname: 'Comfortable Running Shoes - Blue',
    price: '120.00',
    saleprice: '84.99',
    sku: 'SHOES-RUN-BLU',
    upccode: '0048305219',
    department: 'Shoes & Footwear',
    description: 'Professional-grade running shoes with memory foam insoles',
    currency: 'USD'
  },
  {
    productname: 'Elegant Summer Dress - Floral',
    price: '89.99',
    saleprice: '59.99',
    sku: 'DRESS-FLORAL-01',
    upccode: '0019283840',
    department: 'Dresses & Apparel',
    description: 'Light and breezy summer dress with beautiful floral pattern',
    currency: 'USD'
  },
  {
    productname: 'Designer Handbag - Leather',
    price: '199.00',
    saleprice: '129.99',
    sku: 'BAG-LEATHER-01',
    upccode: '0039284756',
    department: 'Bags & Accessories',
    description: 'Genuine leather handbag with spacious compartments',
    currency: 'USD'
  },
  {
    productname: 'Athletic Shorts - Performance',
    price: '65.00',
    saleprice: '44.99',
    sku: 'SHORTS-PERF-01',
    upccode: '0029384756',
    department: 'Clothing & Apparel',
    description: 'Moisture-wicking athletic shorts for active lifestyle',
    currency: 'USD'
  }
];

let accessToken = null;
let requestCount = 0;
let lastRequestTime = 0;

// Utility: Sleep function for rate limiting
async function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

// Utility: Rate-limited fetch
async function rateLimitedFetch(url, options = {}) {
  const now = Date.now();
  const timeSinceLastRequest = now - lastRequestTime;

  if (timeSinceLastRequest < REQUEST_DELAY) {
    await sleep(REQUEST_DELAY - timeSinceLastRequest);
  }

  lastRequestTime = Date.now();
  requestCount++;

  try {
    const response = await fetch(url, options);

    if (!response.ok) {
      throw new Error(`API Error: ${response.status} ${response.statusText}`);
    }

    return await response.json();
  } catch (error) {
    console.error(`Request failed: ${error.message}`);
    throw error;
  }
}

// Step 1: Authenticate with Rakuten Advertising API
async function authenticateRakuten() {
  if (!RAKUTEN_CLIENT_ID || !RAKUTEN_CLIENT_SECRET) {
    throw new Error(
      'Missing required environment variables: RAKUTEN_CLIENT_ID and RAKUTEN_CLIENT_SECRET'
    );
  }

  console.log('Step 1: Authenticating with Rakuten Advertising API...');

  if (DEMO_MODE) {
    console.log('  [DEMO MODE] Simulating authentication...');
    accessToken = 'demo-token-' + Date.now();
    console.log('✓ Authentication successful (demo mode)');
    return accessToken;
  }

  const credentials = Buffer.from(
    `${RAKUTEN_CLIENT_ID}:${RAKUTEN_CLIENT_SECRET}`
  ).toString('base64');

  const authUrl = `${BASE_URL}/${API_VERSION}/auth/token`;
  const authParams = new URLSearchParams();
  authParams.append('grant_type', 'client_credentials');

  if (RAKUTEN_SID) {
    authParams.append('scope', `'sid=${RAKUTEN_SID}'`);
  }

  try {
    const response = await fetch(authUrl, {
      method: 'POST',
      headers: {
        'Authorization': `Basic ${credentials}`,
        'Content-Type': 'application/x-www-form-urlencoded',
        'Accept': 'application/json'
      },
      body: authParams.toString()
    });

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(
        `Authentication failed: ${response.status} ${response.statusText} - ${errorText}`
      );
    }

    const authData = await response.json();
    accessToken = authData.access_token;

    if (!accessToken) {
      throw new Error('No access token returned from authentication');
    }

    console.log('✓ Authentication successful');
    return accessToken;
  } catch (error) {
    console.error('✗ Authentication failed:', error.message);
    throw error;
  }
}

// Step 2: Get joined brands and their mid IDs
async function getJoinedBrands() {
  console.log('\nStep 2: Retrieving joined brands...');

  if (DEMO_MODE) {
    console.log('  [DEMO MODE] Using sample brands...');
    return DEMO_BRANDS;
  }

  const brandsUrl = `${BASE_URL}/${API_VERSION}/advertisers`;

  try {
    const data = await rateLimitedFetch(brandsUrl, {
      method: 'GET',
      headers: {
        'Authorization': `Bearer ${accessToken}`,
        'Accept': 'application/json'
      }
    });

    const brands = [];
    if (data.advertisers && Array.isArray(data.advertisers)) {
      for (const advertiser of data.advertisers) {
        if (advertiser.mid && advertiser.name) {
          brands.push({
            mid: advertiser.mid,
            name: advertiser.name,
            category: advertiser.category || 'Fashion'
          });
        }
      }
    }

    console.log(`✓ Retrieved ${brands.length} joined brands`);
    return brands;
  } catch (error) {
    console.error('✗ Failed to retrieve brands:', error.message);
    return [];
  }
}

// Step 3: Pull fashion/apparel products with rate limiting
async function fetchProducts(brands) {
  console.log('\nStep 3: Fetching fashion and apparel products...');

  const products = {};
  let totalProductCount = 0;
  const failedMids = [];

  // Department mapping for existing Dealux structure
  const DEPARTMENT_MAP = {
    'clothing': 'Clothing & Shoes',
    'apparel': 'Clothing & Shoes',
    'dresses': 'Clothing & Shoes',
    'tops': 'Clothing & Shoes',
    'bottoms': 'Clothing & Shoes',
    'outerwear': 'Clothing & Shoes',
    'sportswear': 'Clothing & Shoes',
    'swimwear': 'Clothing & Shoes',
    'shoes': 'Shoes, Bags & Accessories',
    'footwear': 'Shoes, Bags & Accessories',
    'bags': 'Shoes, Bags & Accessories',
    'accessories': 'Shoes, Bags & Accessories',
    'default': 'Shop by Brand'
  };

  for (const brand of brands) {
    if (totalProductCount >= PRODUCT_CAP) {
      console.log(`Reached product cap of ${PRODUCT_CAP}. Stopping fetch.`);
      break;
    }

    console.log(`  Fetching products for: ${brand.name} (MID: ${brand.mid})`);

    let midProductCount = 0;

    for (let page = 1; page <= MAX_PAGES_PER_MID; page++) {
      if (totalProductCount >= PRODUCT_CAP) {
        break;
      }

      try {
        let data;

        if (DEMO_MODE) {
          // In demo mode, return sample products for first page
          if (page === 1) {
            data = { products: DEMO_PRODUCTS_TEMPLATE };
          } else {
            data = { products: [] };
          }
        } else {
          // Build product search URL with fashion category filters
          const categoryFilter = 'apparel,clothing,shoes,accessories,bags,footwear,outerwear,dresses,sportswear,swimwear';
          const productUrl =
            `${BASE_URL}/${API_VERSION}/products?mid=${brand.mid}&category=${categoryFilter}` +
            `&pagesize=${PRODUCTS_PER_PAGE}&pagenumber=${page}` +
            `&sort=saleprice&order=asc`;

          data = await rateLimitedFetch(productUrl, {
            method: 'GET',
            headers: {
              'Authorization': `Bearer ${accessToken}`,
              'Accept': 'application/json'
            }
          });
        }

        if (!data.products || data.products.length === 0) {
          break; // No more products for this brand
        }

        for (const item of data.products) {
          if (totalProductCount >= PRODUCT_CAP) {
            break;
          }

          // Filter: only include items with valid sale price lower than regular price
          const regularPrice = parseFloat(item.price) || 0;
          const salePrice = parseFloat(item.saleprice) || regularPrice;

          if (!item.saleprice || salePrice >= regularPrice) {
            continue; // Skip items without meaningful discounts
          }

          if (!item.sku || !item.productname) {
            continue; // Skip incomplete items
          }

          // Create product ID (rakuten-mid-sku format)
          const productId = `rakuten-${brand.mid}-${(item.sku || item.upccode || Math.random().toString(36).substr(2, 9)).toLowerCase().replace(/\W+/g, '-')}`;

          // Determine department
          const category = (item.department || '').toLowerCase();
          const department = Object.keys(DEPARTMENT_MAP).some(key =>
            category.includes(key)
          ) ? DEPARTMENT_MAP[Object.keys(DEPARTMENT_MAP).find(key =>
            category.includes(key)
          )] : DEPARTMENT_MAP['default'];

          // Create placeholder image URL if not provided
          const imageUrl = item.imageurl ||
            `https://via.placeholder.com/300x300?text=${encodeURIComponent(item.productname)}`;

          // Build product record matching existing format:
          // [title, price, currency, brand, imageUrl, affiliateLink, description, metadata]
          const product = [
            item.productname,
            salePrice.toFixed(2),
            item.currency || 'USD',
            brand.name,
            imageUrl, // Keep external merchant CDN URL with lazy loading
            item.linkurl || '', // Affiliate click URL
            item.description || `Discover ${item.productname} at ${brand.name}`,
            {
              merchant_category: item.department || category,
              sku: item.sku,
              upc: item.upccode,
              regular_price: regularPrice.toFixed(2),
              sale_price: salePrice.toFixed(2),
              discount_percent: ((1 - salePrice / regularPrice) * 100).toFixed(0),
              department,
              merchant: brand.name,
              source: 'rakuten',
              mid: brand.mid,
              in_stock: true
            }
          ];

          products[productId] = product;
          totalProductCount++;
          midProductCount++;

          if (totalProductCount % 100 === 0) {
            console.log(`    Progress: ${totalProductCount}/${PRODUCT_CAP} products`);
          }
        }

        // Check if there are more pages
        if (data.products.length < PRODUCTS_PER_PAGE) {
          break;
        }

      } catch (error) {
        console.error(`    ✗ Error fetching page ${page}:`, error.message);
        if (page === 1) {
          failedMids.push(brand.mid);
        }
        break;
      }
    }

    console.log(`    ✓ Fetched ${midProductCount} products for ${brand.name}`);
  }

  if (failedMids.length > 0) {
    console.log(`\n⚠ Failed to fetch products for ${failedMids.length} brands`);
  }

  console.log(`\n✓ Total products fetched: ${totalProductCount}`);
  return products;
}

// Step 4: Pull active coupons and deals
async function fetchDeals(brands) {
  console.log('\nStep 4: Fetching active coupons and deals...');

  const deals = [];

  if (DEMO_MODE) {
    console.log('  [DEMO MODE] Generating sample deals...');
    for (const brand of brands) {
      deals.push({
        brand: brand.name,
        mid: brand.mid,
        title: `Save 20% on ${brand.name}`,
        description: `Exclusive offer: Get 20% off your entire purchase at ${brand.name}`,
        code: 'SAVE20',
        discount: '20%',
        start_date: new Date().toISOString(),
        end_date: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString(),
        affiliate_url: `https://rakuten.com/r/${brand.mid}`,
        source: 'rakuten'
      });
    }
    return deals;
  }

  for (const brand of brands) {
    try {
      const dealsUrl = `${BASE_URL}/${API_VERSION}/promotions?mid=${brand.mid}&status=active`;

      const data = await rateLimitedFetch(dealsUrl, {
        method: 'GET',
        headers: {
          'Authorization': `Bearer ${accessToken}`,
          'Accept': 'application/json'
        }
      });

      if (data.promotions && Array.isArray(data.promotions)) {
        for (const promo of data.promotions) {
          // Filter out expired offers
          if (promo.enddate) {
            const endDate = new Date(promo.enddate);
            if (endDate < new Date()) {
              continue; // Skip expired
            }
          }

          const deal = {
            brand: brand.name,
            mid: brand.mid,
            title: promo.promotiontitle || promo.description,
            description: promo.description || promo.promotiontitle,
            code: promo.code || '',
            discount: promo.discount || '',
            start_date: promo.startdate,
            end_date: promo.enddate,
            affiliate_url: promo.linkurl || '',
            source: 'rakuten'
          };

          deals.push(deal);
        }
      }
    } catch (error) {
      // Non-fatal: continue with other brands
      console.log(`    ⚠ Warning fetching deals for ${brand.name}:`, error.message);
    }
  }

  console.log(`✓ Fetched ${deals.length} active deals/coupons`);
  return deals;
}

// Step 5: Integrate products into catalog structure
async function integrateProducts(products) {
  console.log('\nStep 5: Integrating products into catalog...');

  const dataDir = path.join(__dirname, '..', 'data');
  const listDir = path.join(dataDir, 'list');
  const awaitDir = path.join(dataDir, 'awin');

  // Ensure directories exist
  [dataDir, listDir, awaitDir].forEach(dir => {
    if (!fs.existsSync(dir)) {
      fs.mkdirSync(dir, { recursive: true });
    }
  });

  // Load existing products from AWIN files
  let productsByBrand = {};
  let allProductsData = {};

  // Load existing products
  try {
    const files = fs.readdirSync(awaitDir).filter(f => f.endsWith('.json'));
    for (const file of files) {
      const content = JSON.parse(fs.readFileSync(path.join(awaitDir, file), 'utf8'));
      Object.assign(allProductsData, content);
    }
    console.log(`  Loaded ${Object.keys(allProductsData).length} existing products`);
  } catch (error) {
    console.log('  Note: No existing products found, starting fresh');
  }

  // Add Rakuten products
  const rakutenProducts = {};
  for (const [productId, product] of Object.entries(products)) {
    rakutenProducts[productId] = product;
    const metadata = product[7] || {};
    const brandSlug = `rakuten-${metadata.mid}`;

    if (!productsByBrand[brandSlug]) {
      productsByBrand[brandSlug] = [];
    }
    productsByBrand[brandSlug].push(productId);
  }

  // Merge with existing
  Object.assign(allProductsData, rakutenProducts);

  // Save all products (split into chunks by index number)
  const chunkSize = Math.ceil(Object.keys(allProductsData).length / 50);
  let chunkIndex = 0;
  let chunk = {};
  let productIndex = 0;

  for (const [productId, product] of Object.entries(allProductsData)) {
    chunk[productId] = product;
    productIndex++;

    if (Object.keys(chunk).length >= chunkSize) {
      fs.writeFileSync(
        path.join(awaitDir, `${chunkIndex}.json`),
        JSON.stringify(chunk, null, 2)
      );
      console.log(`  Saved chunk ${chunkIndex} (${Object.keys(chunk).length} products)`);
      chunkIndex++;
      chunk = {};
    }
  }

  if (Object.keys(chunk).length > 0) {
    fs.writeFileSync(
      path.join(awaitDir, `${chunkIndex}.json`),
      JSON.stringify(chunk, null, 2)
    );
    console.log(`  Saved chunk ${chunkIndex} (${Object.keys(chunk).length} products)`);
  }

  // Save brand-specific product lists
  for (const [brandSlug, productIds] of Object.entries(productsByBrand)) {
    const brandFile = path.join(listDir, `brand-${brandSlug}.json`);
    fs.writeFileSync(brandFile, JSON.stringify(productIds, null, 2));
  }

  console.log(`✓ Integrated ${Object.keys(rakutenProducts).length} Rakuten products`);
  return Object.keys(rakutenProducts).length;
}

// Step 6: Integrate deals into catalog structure
async function integrateDeals(deals) {
  console.log('\nStep 6: Integrating deals into catalog...');

  const dataDir = path.join(__dirname, '..', 'data');
  const freeOffersFile = path.join(dataDir, 'free-offers.json');

  // Load existing free offers
  let freeOffers = [];
  try {
    freeOffers = JSON.parse(fs.readFileSync(freeOffersFile, 'utf8'));
  } catch (error) {
    console.log('  Note: No existing free offers found, starting fresh');
  }

  // Add Rakuten deals as free offers/coupons
  const rakutenDeals = deals.map((deal, index) => ({
    advertiserId: deal.mid,
    brand: deal.brand,
    region: 'US',
    language: 'en-US',
    slug: `rakuten-${deal.mid}-${deal.code || index}`.toLowerCase().replace(/\W+/g, '-'),
    offer_type: 'coupon',
    offer_label: deal.code ? `Code: ${deal.code}` : 'Promo',
    card_title: deal.title,
    card_description: deal.description,
    cta_text: 'View offer',
    offer_terms: `Valid until ${deal.end_date || 'ongoing'}`,
    affiliate_disclosure: 'Affiliate disclosure: Dealux may earn a commission if you complete an eligible action through this link.',
    image_url: `https://rakuten.com/images/${deal.mid}.png`,
    affiliate_url: deal.affiliate_url,
    article_title: deal.title,
    category: 'coupons',
    category_label: 'Coupons & Deals',
    source: 'rakuten'
  }));

  // Merge (avoid duplicates by brand+code)
  const existingCodes = new Set(
    freeOffers
      .filter(o => o.source === 'rakuten')
      .map(o => o.slug)
  );

  const newDeals = rakutenDeals.filter(d => !existingCodes.has(d.slug));

  // Remove old Rakuten deals, add new ones
  freeOffers = freeOffers.filter(o => o.source !== 'rakuten');
  freeOffers.push(...newDeals);

  fs.writeFileSync(freeOffersFile, JSON.stringify(freeOffers, null, 2));
  console.log(`✓ Integrated ${newDeals.length} new Rakuten deals/coupons`);

  return newDeals.length;
}

// Main execution
async function main() {
  try {
    console.log('═══════════════════════════════════════════════════════');
    console.log('  Rakuten Advertising API Sync for Dealux');
    if (DEMO_MODE) {
      console.log('  [DEMO MODE]');
    }
    console.log('═══════════════════════════════════════════════════════\n');

    // Authenticate
    await authenticateRakuten();

    // Get brands
    const brands = await getJoinedBrands();
    if (brands.length === 0) {
      console.error('No joined brands found. Exiting.');
      process.exit(1);
    }

    // Fetch products and deals
    const products = await fetchProducts(brands);
    const deals = await fetchDeals(brands);

    // Integrate into catalog
    const productsAdded = await integrateProducts(products);
    const dealsAdded = await integrateDeals(deals);

    // Summary
    console.log('\n═══════════════════════════════════════════════════════');
    console.log('  Sync Summary');
    console.log('═══════════════════════════════════════════════════════');
    console.log(`Brands:          ${brands.length}`);
    console.log(`Products added:  ${productsAdded}`);
    console.log(`Deals added:     ${dealsAdded}`);
    console.log(`API Requests:    ${requestCount}`);
    console.log(`Rate limit:      ${RATE_LIMIT_REQ_PER_MIN} req/min`);
    console.log('═══════════════════════════════════════════════════════\n');

    console.log('✓ Sync complete! Products and deals are ready for the next build.');

  } catch (error) {
    console.error('\n✗ Sync failed:', error.message);
    process.exit(1);
  }
}

// Run if executed directly
main();

export {
  authenticateRakuten,
  getJoinedBrands,
  fetchProducts,
  fetchDeals,
  integrateProducts,
  integrateDeals
};
