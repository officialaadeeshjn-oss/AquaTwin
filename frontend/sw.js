/**
 * AquaTwin v2 Service Worker
 * Enables offline functionality and caching
 */
const CACHE_NAME = 'aquatwin-v2.0.11';
const STATIC_ASSETS = [
    '/',
    '/index.html',
    '/assets/css/main.css?v=2.0.11',
    '/assets/js/config.js?v=2.0.11',
    '/assets/js/api.js?v=2.0.11',
    '/assets/js/map.js?v=2.0.11',
    '/assets/js/charts.js?v=2.0.11',
    '/assets/js/ui.js?v=2.0.11',
    '/assets/js/app.js?v=2.0.11',
    'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css',
    'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js',
    'https://cdn.plot.ly/plotly-2.27.0.min.js',
];

const API_CACHE_NAME = 'aquatwin-api-v2.0.11';
const API_CACHE_DURATION = 5 * 60 * 1000; // 5 minutes

// Install event - cache static assets
self.addEventListener('install', (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then((cache) => {
                console.log('[SW] Caching static assets');
                return cache.addAll(STATIC_ASSETS);
            })
            .then(() => self.skipWaiting())
    );
});

// Activate event - clean old caches
self.addEventListener('activate', (event) => {
    event.waitUntil(
        caches.keys().then((cacheNames) => {
            return Promise.all(
                cacheNames
                    .filter((name) => name !== CACHE_NAME && name !== API_CACHE_NAME)
                    .map((name) => caches.delete(name))
            );
        }).then(() => self.clients.claim())
    );
});

// Fetch event - serve from cache, fallback to network
self.addEventListener('fetch', (event) => {
    const { request } = event;
    const url = new URL(request.url);
    
    // Skip non-GET requests
    if (request.method !== 'GET') return;
    
    // Skip chrome-extension and other non-http(s) schemes
    if (!url.protocol.startsWith('http')) return;
    
    // Let API requests pass directly so frontend AbortController handles errors & retries cleanly
    if (url.pathname.startsWith('/api/') || url.pathname === '/health') {
        return;
    }
    
    // Static assets - network-first so updates take effect immediately, with cache fallback
    if (isStaticAsset(url.pathname)) {
        event.respondWith(networkFirstThenCache(request));
        return;
    }
    
    // HTML pages - network-first with cache fallback
    if (request.headers.get('accept')?.includes('text/html')) {
        event.respondWith(networkFirstThenCache(request));
        return;
    }
    
    // Default: network-first
    event.respondWith(networkFirstThenCache(request));
});

// Cache-first strategy (for static assets)
async function cacheFirstThenNetwork(request) {
    const cache = await caches.open(CACHE_NAME);
    const cached = await cache.match(request);
    
    if (cached) {
        return cached;
    }
    
    try {
        const response = await fetch(request);
        if (response.ok) {
            cache.put(request, response.clone());
        }
        return response;
    } catch (error) {
        // Return offline page for navigation requests
        if (request.mode === 'navigate') {
            return caches.match('/index.html');
        }
        throw error;
    }
}

// Network-first strategy (for API and HTML)
async function networkFirstThenCache(request) {
    const cache = await caches.open(
        request.url.includes('/api/') ? API_CACHE_NAME : CACHE_NAME
    );
    
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 5000);
    try {
        const response = await fetch(request, { signal: controller.signal });
        clearTimeout(timer);
        
        if (response.ok) {
            // Cache successful responses
            if (request.url.includes('/api/')) {
                // Only cache GET requests
                if (request.method === 'GET') {
                    cache.put(request, response.clone());
                }
            } else {
                cache.put(request, response.clone());
            }
        }
        
        return response;
    } catch (error) {
        clearTimeout(timer);
        // Network failed, try cache
        const cached = await cache.match(request);
        if (cached) {
            return cached;
        }
        
        // For navigation requests, return offline page
        if (request.mode === 'navigate') {
            return caches.match('/index.html');
        }
        
        // Return offline response for API
        if (request.url.includes('/api/')) {
            return new Response(
                JSON.stringify({ 
                    error: 'Offline', 
                    message: 'No cached data available',
                    offline: true 
                }),
                { 
                    status: 503, 
                    headers: { 'Content-Type': 'application/json' } 
                }
            );
        }
        
        throw error;
    }
}

// Check if URL is a static asset
function isStaticAsset(pathname) {
    const staticExtensions = ['.css', '.js', '.png', '.jpg', '.jpeg', '.gif', '.svg', '.woff', '.woff2', '.ttf', '.eot', '.ico'];
    return staticExtensions.some(ext => pathname.endsWith(ext));
}

// Handle messages from clients
self.addEventListener('message', (event) => {
    if (event.data === 'skipWaiting') {
        self.skipWaiting();
    }
    
    if (event.data === 'clearCache') {
        caches.keys().then(names => {
            names.forEach(name => caches.delete(name));
        });
    }
    
    if (event.data?.type === 'cacheUrls') {
        event.waitUntil(
            caches.open(CACHE_NAME).then(cache => cache.addAll(event.data.urls))
        );
    }
});

// Periodic cache cleanup
self.addEventListener('periodicsync', (event) => {
    if (event.tag === 'cleanup-cache') {
        event.waitUntil(cleanupOldCaches());
    }
});

async function cleanupOldCaches() {
    const cache = await caches.open(API_CACHE_NAME);
    const requests = await cache.keys();
    const now = Date.now();
    
    for (const request of requests) {
        const response = await cache.match(request);
        const cachedTime = response.headers.get('sw-cached-time');
        if (cachedTime && (now - parseInt(cachedTime)) > API_CACHE_DURATION) {
            await cache.delete(request);
        }
    }
}

// Handle push notifications (for alerts)
self.addEventListener('push', (event) => {
    if (!event.data) return;
    
    const data = event.data.json();
    const options = {
        body: data.body,
        icon: '/assets/images/icon-192.png',
        badge: '/assets/images/badge-72.png',
        vibrate: [200, 100, 200],
        data: data.data || {},
        actions: [
            { action: 'view', title: 'View Details' },
            { action: 'dismiss', title: 'Dismiss' },
        ],
    };
    
    event.waitUntil(
        self.registration.showNotification(data.title, options)
    );
});

self.addEventListener('notificationclick', (event) => {
    event.notification.close();
    
    if (event.action === 'view') {
        event.waitUntil(
            clients.openWindow(event.notification.data?.url || '/')
        );
    }
});