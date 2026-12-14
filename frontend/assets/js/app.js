/**
 * AquaTwin v2 Main Application
 * Initializes all modules and coordinates the app
 */
(function() {
    'use strict';
    
    // Global instances
    window.aquaTwinAPI = null;
    window.aquaTwinMap = null;
    window.aquaTwinCharts = null;
    window.ui = null;
    
    // State
    let isInitialized = false;
    let initializationPromise = null;
    
    // ==================== Initialization ====================
    
    async function init() {
        if (isInitialized) return;
        if (initializationPromise) return initializationPromise;
        
        initializationPromise = _doInit();
        return initializationPromise;
    }
    
    async function _doInit() {
        console.log('🌊 Initializing AquaTwin v2...');
        
        try {
            // 1. Initialize API client
            window.aquaTwinAPI = typeof window.AquaTwinAPI === 'function'
                ? new window.AquaTwinAPI()
                : (window.AquaTwinAPIClass ? new window.AquaTwinAPIClass() : window.aquaTwinAPI);
            console.log('✓ API client initialized');
            
            // 2. Check API health
            try {
                await window.aquaTwinAPI.healthCheck();
                console.log('✓ Backend connected');
            } catch (err) {
                console.warn('Backend not available, using sample data:', err.message);
            }
            
            // 3. Initialize map
            window.aquaTwinMap = new window.AquaTwinMap();
            console.log('✓ Map initialized');
            
            // 3.5 Restore view from URL
            window.aquaTwinMap.restoreFromURL();
            
            // 4. Initialize charts
            window.aquaTwinCharts = new window.AquaTwinCharts();
            console.log('✓ Charts initialized');
            
            // 5. Initialize UI
            window.ui = new window.AquaTwinUI();
            console.log('✓ UI initialized');
            
            // 5. Load initial data
            await _loadInitialData();
            
            // 6. Setup global event listeners
            _setupGlobalEvents();
            
            // 7. Handle PWA install prompt
            _setupPWA();
            
            isInitialized = true;
            console.log('🎉 AquaTwin v2 ready!');
            
            // Hide loading if shown
            const loadingOverlay = document.getElementById('loading-overlay');
            if (loadingOverlay) loadingOverlay.hidden = true;
            
            // Dispatch ready event
            window.dispatchEvent(new CustomEvent('aquatwinReady'));
            
        } catch (err) {
            console.error('Failed to initialize AquaTwin:', err);
            _showInitError(err);
            throw err;
        }
    }
    
    async function _loadInitialData() {
        try {
            // Load waterbodies
            const result = await window.aquaTwinAPI.getWaterbodies({ limit: 100 });
            console.log(`Loaded ${result.total} waterbodies`);
            
            // Add to map
            window.aquaTwinMap.addWaterbodies(result.waterbodies);
            
            // Check if URL has waterbody to select
            const params = new URLSearchParams(window.location.search);
            const wbId = params.get('wb');
            if (wbId) {
                // Wait a bit for map to settle
                setTimeout(() => {
                    window.dispatchEvent(new CustomEvent('waterbodySelect', { detail: { waterbodyId: wbId } }));
                }, 500);
            }
            
        } catch (err) {
            console.error('Failed to load initial data:', err);
            // Use sample data from map module
            console.log('Using sample data from map module');
        }
    }
    
    function _setupGlobalEvents() {
        // Waterbody selection
        window.addEventListener('waterbodySelect', (e) => {
            const { waterbodyId, waterbody } = e.detail;
            if (waterbody) {
                window.ui.showWaterbodyDetails(waterbody);
            } else if (waterbodyId) {
                window.aquaTwinAPI.getWaterbody(waterbodyId)
                    .then(wb => {
                        if (window.aquaTwinMap) {
                            window.aquaTwinMap.selectWaterbody(wb);
                        } else {
                            window.ui.showWaterbodyDetails(wb);
                        }
                    })
                    .catch(err => console.error('Failed to load waterbody:', err));
            }
        });
        
        // Waterbody selected (from map click)
        window.addEventListener('waterbodySelected', (e) => {
            const { waterbody } = e.detail;
            window.ui.showWaterbodyDetails(waterbody);
        });
        
        // Nearby waterbodies found
        window.addEventListener('nearbyWaterbodies', (e) => {
            const { waterbodies } = e.detail;
            if (waterbodies.length) {
                window.ui.showToast(`Found ${waterbodies.length} nearby waterbodies`, 'success');
                window.ui.openSheet('half');
            } else {
                window.ui.showToast('No waterbodies found nearby', 'info');
            }
        });
        
        // Pin events - automatically load complete 5-year pin report
        window.addEventListener('pinDropped', (e) => {
            const { lat, lng } = e.detail;
            window.ui?.showPinReport(lat, lng);
        });

        window.addEventListener('pinMoved', (e) => {
            const { lat, lng } = e.detail;
            window.ui?.showPinReport(lat, lng);
        });
        
        window.addEventListener('pinCleared', () => {
            // Pin was cleared
        });
        
        // Map click (for pin placement)
        window.addEventListener('mapClick', (e) => {
            const { lat, lng } = e.detail;
            window.aquaTwinMap.placePin(lat, lng);
        });
        
        // Draw complete
        window.addEventListener('drawComplete', (e) => {
            const { waterbodies } = e.detail;
            if (waterbodies.length) {
                window.ui.showToast(`Found ${waterbodies.length} waterbodies in area`, 'success');
                // Show in list
            } else {
                window.ui.showToast('No waterbodies in drawn area', 'info');
            }
        });
        
        // Restore waterbody from URL
        window.addEventListener('restoreWaterbody', (e) => {
            const { waterbodyId } = e.detail;
            window.aquaTwinAPI.getWaterbody(waterbodyId)
                .then(wb => window.ui.showWaterbodyDetails(wb))
                .catch(err => console.error('Failed to restore waterbody:', err));
        });
        
        // Layer change
        window.addEventListener('layerChange', (e) => {
            window.aquaTwinMap.setLayer(e.detail.layer);
        });
        
        // Place pin from external
        window.addEventListener('placePin', (e) => {
            window.aquaTwinMap.placePin(e.detail.lat, e.detail.lng);
        });
        
        // Clear pin
        window.addEventListener('clearPin', () => {
            window.aquaTwinMap.clearPin();
        });
    }
    
    function _setupPWA() {
        // Handle install prompt
        let deferredPrompt;
        window.addEventListener('beforeinstallprompt', (e) => {
            e.preventDefault();
            deferredPrompt = e;
            // Show install button
            const installBtn = document.getElementById('install-btn');
            if (installBtn) installBtn.style.display = 'block';
        });
        
        // Handle install button click
        document.addEventListener('click', (e) => {
            if (e.target.id === 'install-btn' && deferredPrompt) {
                deferredPrompt.prompt();
                deferredPrompt.userChoice.then((choice) => {
                    if (choice.outcome === 'accepted') {
                        console.log('User accepted install');
                    }
                    deferredPrompt = null;
                });
            }
        });
        
        // Register service worker
        if ('serviceWorker' in navigator) {
            navigator.serviceWorker.register('/sw.js')
                .then(reg => console.log('SW registered:', reg.scope))
                .catch(err => console.warn('SW registration failed:', err));
        }
    }
    
    function _showInitError(err) {
        const overlay = document.getElementById('loading-overlay');
        if (overlay) {
            overlay.innerHTML = `
                <div style="color:white;text-align:center;padding:20px;">
                    <h2>⚠️ Initialization Failed</h2>
                    <p>${err.message}</p>
                    <button class="btn btn-primary" onclick="location.reload()">Retry</button>
                </div>
            `;
            overlay.hidden = false;
        }
    }
    
    // ==================== Utility Functions ====================
    
    // Debounce utility
    function debounce(fn, delay) {
        let timeoutId;
        return (...args) => {
            clearTimeout(timeoutId);
            timeoutId = setTimeout(() => fn.apply(this, args), delay);
        };
    }
    
    // Throttle utility
    function throttle(fn, limit) {
        let inThrottle;
        return (...args) => {
            if (!inThrottle) {
                fn.apply(this, args);
                inThrottle = true;
                setTimeout(() => inThrottle = false, limit);
            }
        };
    }
    
    // Format number with locale
    function formatNumber(num, precision = 2) {
        if (num === null || num === undefined || isNaN(num)) return 'N/A';
        return num.toLocaleString(undefined, { 
            minimumFractionDigits: precision, 
            maximumFractionDigits: precision 
        });
    }
    
    // Format date
    function formatDate(date, format = 'short') {
        if (!date) return 'N/A';
        const d = new Date(date);
        if (isNaN(d.getTime())) return 'Invalid date';
        
        const options = {
            short: { month: 'short', year: 'numeric' },
            long: { month: 'long', day: 'numeric', year: 'numeric' },
            datetime: { month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' },
        };
        return d.toLocaleDateString(undefined, options[format] || options.short);
    }
    
    // Get verdict config
    function getVerdictConfig(verdict) {
        return window.AQUATWIN_CONFIG?.VERDICT?.[verdict] || { 
            label: verdict, 
            color: '#6c757d', 
            icon: '❓',
            description: 'Unknown verdict' 
        };
    }
    
    // Get tier config
    function getTierConfig(tier) {
        return window.AQUATWIN_CONFIG?.TIER?.[tier] || { 
            label: tier, 
            color: '#6c757d' 
        };
    }
    
    // Get risk config
    function getRiskConfig(risk) {
        return window.AQUATWIN_CONFIG?.RISK?.[risk] || { 
            label: risk, 
            color: '#6c757d' 
        };
    }
    
    // Get water body type config
    function getWaterBodyTypeConfig(type) {
        return window.AQUATWIN_CONFIG?.WATER_BODY_TYPE?.[type] || { 
            label: type, 
            icon: '🏞️', 
            color: '#95a5a6' 
        };
    }
    
    // Get confidence config
    function getConfidenceConfig(confidence) {
        return window.AQUATWIN_CONFIG?.CONFIDENCE?.[confidence] || { 
            label: confidence, 
            color: '#6c757d' 
        };
    }
    
    // Show/hide loading
    function showLoading(text = 'Loading...') {
        const overlay = document.getElementById('loading-overlay');
        const textEl = document.getElementById('loading-text');
        if (textEl) textEl.textContent = text;
        if (overlay) overlay.hidden = false;
    }
    
    function hideLoading() {
        const overlay = document.getElementById('loading-overlay');
        if (overlay) overlay.hidden = true;
    }
    
    // Show toast notification
    function showToast(message, type = 'info', duration = 4000) {
        if (window.ui) {
            window.ui.showToast(message, type, duration);
        } else {
            // Fallback
            const toast = document.createElement('div');
            toast.className = `toast ${type}`;
            toast.style.cssText = `
                position: fixed; bottom: 20px; right: 20px; z-index: 10000;
                background: var(--gray-900); color: white; padding: 12px 16px;
                border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.2);
                max-width: 320px; animation: slideIn 0.3s ease;
            `;
            toast.textContent = message;
            document.body.appendChild(toast);
            setTimeout(() => toast.remove(), duration);
        }
    }
    
    // Format utilities
    function formatNumber(num, precision = 2) {
        if (num === null || num === undefined || isNaN(num)) return '—';
        return Number(num).toLocaleString(undefined, { 
            minimumFractionDigits: precision, 
            maximumFractionDigits: precision 
        });
    }
    
    function formatDate(date, format = 'short') {
        if (!date) return '—';
        const d = new Date(date);
        if (isNaN(d.getTime())) return 'Invalid';
        const opts = {
            short: { month: 'short', year: 'numeric' },
            long: { month: 'long', day: 'numeric', year: 'numeric' },
            datetime: { month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' },
        };
        return d.toLocaleDateString(undefined, opts[format] || opts.short);
    }
    
    // Expose utilities globally
    window.AquaTwinUtils = {
        debounce,
        throttle,
        formatNumber,
        formatDate,
        getVerdictConfig,
        getTierConfig,
        getRiskConfig,
        getWaterBodyTypeConfig,
        getConfidenceConfig,
        showLoading,
        hideLoading,
        showToast,
    };
    
    // ==================== Auto-initialize ====================
    
    // Wait for DOM
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
    
    // Expose init for manual control
    window.AquaTwinInit = init;
    
})();

// Service Worker registration
if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
        navigator.serviceWorker.register('/sw.js')
            .then(reg => console.log('SW registered:', reg.scope))
            .catch(err => console.warn('SW registration failed:', err));
    });
}

// Export for modules
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { init };
}