/**
 * AquaTwin v2 UI Module
 * Handles UI components, bottom sheet, toasts, modals, theme, etc.
 */
class AquaTwinUI {
    constructor() {
        this.bottomSheet = null;
        this.sheetState = 'closed'; // closed, peek, half, full
        this.activeTab = 'overview';
        this.currentWaterbody = null;
        this.toasts = [];
        this.drawMode = null;
        
        this._initElements();
        this._initEventListeners();
        this._loadTheme();
        this._restoreState();
        this._standards = null;
        this._loadStandards();
    }

    async _loadStandards() {
        try {
            this._standards = await window.aquaTwinAPI?.getJudgmentStandards();
        } catch (_) {
            this._standards = null;
        }
    }

    _getStandards() {
        if (this._standards) return this._standards;
        return {
            drinking: {
                ph: { min: 6.5, max: 8.5, unit: '' }, tds: { max: 500, unit: 'mg/L' },
                turbidity: { max: 1, unit: 'NTU' }, fluoride: { max: 1.0, unit: 'mg/L' },
                arsenic: { max: 0.01, unit: 'mg/L' }, nitrate: { max: 45, unit: 'mg/L' },
                iron: { max: 0.3, unit: 'mg/L' }, manganese: { max: 0.1, unit: 'mg/L' },
                total_hardness: { max: 200, unit: 'mg/L' }, chloride: { max: 250, unit: 'mg/L' },
                sulfate: { max: 200, unit: 'mg/L' }, total_coliform: { max: 0, unit: 'MPN/100ml' },
                e_coli: { max: 0, unit: 'MPN/100ml' }, lead: { max: 0.01, unit: 'mg/L' },
                cadmium: { max: 0.003, unit: 'mg/L' }, chromium: { max: 0.05, unit: 'mg/L' },
                mercury: { max: 0.001, unit: 'mg/L' }, ammonia: { max: 0.5, unit: 'mg/L' },
                phosphate: { max: 0.1, unit: 'mg/L' }, dissolved_oxygen: { min: 5, unit: 'mg/L' },
                bod: { max: 5, unit: 'mg/L' }, cod: { max: 10, unit: 'mg/L' },
            },
            bathing: {
                ph: { min: 6.5, max: 8.5 }, bod: { max: 3 }, dissolved_oxygen: { min: 5 },
                fecal_coliform: { max: 500 }, total_coliform: { max: 5000 },
            },
            irrigation: {
                ph: { min: 6.0, max: 8.5 }, ec: { max: 2250 }, chloride: { max: 600 },
                sulfate: { max: 1000 }, nitrate: { max: 100 }, fluoride: { max: 1.0 },
            },
            fishing: {
                ph: { min: 6.5, max: 8.5 }, dissolved_oxygen: { min: 4 }, bod: { max: 6 }, ammonia: { max: 1.0 },
            },
        };
    }

    _formatStdCell(stdObj) {
        if (!stdObj) return '—';
        if (stdObj.min != null && stdObj.max != null) return `${stdObj.min}-${stdObj.max}`;
        if (stdObj.max != null) return `&le; ${stdObj.max}`;
        if (stdObj.min != null) return `&ge; ${stdObj.min}`;
        return '—';
    }

    _getOrderedAllParameters(detailsMap = {}, contamList = []) {
        const merged = new Map();
        Object.entries(detailsMap || {}).forEach(([k, v]) => merged.set(k, v));
        (contamList || []).forEach(c => {
            if (!merged.has(c.parameter)) merged.set(c.parameter, c);
        });
        return Array.from(merged.values()).sort((a, b) => {
            const aEx = a.status === 'exceeds_limit' ? 0 : 1;
            const bEx = b.status === 'exceeds_limit' ? 0 : 1;
            if (aEx !== bEx) return aEx - bEx;
            return (b.exceedance_rate || 0) - (a.exceedance_rate || 0) || a.parameter.localeCompare(b.parameter);
        });
    }

    _buildAllParameterRows(paramsList = [], filter = 'all') {
        const stds = this._getStandards();
        const filtered = paramsList.filter(p => {
            if (filter === 'exceeding') return p.status === 'exceeds_limit';
            if (filter === 'safe') return p.status !== 'exceeds_limit';
            return true;
        });
        if (!filtered.length) {
            return '<tr><td colspan="10">No parameters match this filter.</td></tr>';
        }
        return filtered.map(p => {
            const name = p.parameter;
            const unit = p.unit ? ` ${p.unit}` : '';
            const isExceed = p.status === 'exceeds_limit';
            const dLim = stds.drinking?.[name];
            const bLim = stds.bathing?.[name];
            const iLim = stds.irrigation?.[name];
            const fLim = stds.fishing?.[name];
            return `
                <tr>
                    <td><strong>${name}</strong></td>
                    <td>${p.mean != null ? p.mean.toFixed(3) : 'N/A'}${unit}</td>
                    <td>${p.min != null && p.max != null ? `${p.min.toFixed(2)} – ${p.max.toFixed(2)}` : 'N/A'}</td>
                    <td>${this._formatStdCell(dLim)}</td>
                    <td>${this._formatStdCell(bLim)}</td>
                    <td>${this._formatStdCell(iLim)}</td>
                    <td>${this._formatStdCell(fLim)}</td>
                    <td class="${isExceed ? 'exceed' : 'within'}">${((p.exceedance_rate || 0) * 100).toFixed(0)}% (${p.exceedance_count ?? 0}/${p.count ?? 0})</td>
                    <td>${p.trend || 'stable'}</td>
                    <td><span class="badge ${isExceed ? 'badge-estimated' : 'badge-measured'}">${isExceed ? 'EXCEEDS' : 'WITHIN LIMIT'}</span></td>
                </tr>
            `;
        }).join('');
    }
    
    _initElements() {
        // Bottom sheet
        this.bottomSheet = document.getElementById('bottom-sheet');
        this.sheetContent = document.getElementById('sheet-content');
        this.sheetHandle = this.bottomSheet?.querySelector('.sheet-handle');
        
        // Header buttons
        this.wqiDirectoryBtn = document.getElementById('wqi-directory-btn');
        this.locateBtn = document.getElementById('locate-btn');
        this.layersBtn = document.getElementById('layers-btn');
        this.themeToggle = document.getElementById('theme-toggle');
        
        // Search
        this.searchInput = document.getElementById('search-input');
        this.searchSuggestions = document.getElementById('search-suggestions');
        this.drawBtn = document.getElementById('draw-btn');
        
        // Tabs
        this.tabButtons = document.querySelectorAll('.tab-btn');
        this.tabPanels = document.querySelectorAll('.tab-panel');
        
        // Loading
        this.loadingOverlay = document.getElementById('loading-overlay');
        this.loadingText = document.getElementById('loading-text');
        
        // Toast container
        this.toastContainer = document.getElementById('toast-container');
        
        // Sheet state
        this.sheetState = 'closed';
        this.sheetPeekHeight = 80; // px when peeked
        this.sheetHalfHeight = window.innerHeight * 0.5;
        this.sheetFullHeight = window.innerHeight * 0.85;
    }
    
    _initEventListeners() {
        // Bottom sheet drag
        this._initSheetDrag();
        
        // Header buttons
        this.wqiDirectoryBtn?.addEventListener('click', () => this.showWQIDirectory({ lat: 12.9716, lng: 77.5946, search: '' }));
        this.locateBtn?.addEventListener('click', () => this._requestLocation());
        this.layersBtn?.addEventListener('click', () => this._showLayerPicker());
        this.themeToggle?.addEventListener('click', () => this._toggleTheme());
        
        // Search
        this.searchInput?.addEventListener('input', this._debounce(() => this._handleSearch(), 300));
        this.searchInput?.addEventListener('focus', () => this._showSearchSuggestions());
        this.searchInput?.addEventListener('blur', () => setTimeout(() => this._hideSearchSuggestions(), 200));
        this.searchInput?.addEventListener('keydown', (e) => this._handleSearchKeydown(e));
        
        // Draw button
        this.drawBtn?.addEventListener('click', () => this._toggleDrawMode());
        
        // Tabs
        this.tabButtons.forEach(btn => {
            btn.addEventListener('click', () => this._switchTab(btn.dataset.tab));
        });
        
        // Close sheet on escape
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') this.closeSheet();
        });
        
        // Click outside search to close
        document.addEventListener('click', (e) => {
            if (!e.target.closest('.search-bar')) {
                this._hideSearchSuggestions();
            }
        });
        
        // Window resize
        window.addEventListener('resize', this._debounce(() => this._onResize(), 150));
        
        // Service worker update
        if ('serviceWorker' in navigator) {
            navigator.serviceWorker.addEventListener('controllerchange', () => {
                this.showToast('New version available. Refresh to update.', 'info');
            });
        }
    }
    
    // ==================== Bottom Sheet ====================
    
    _initSheetDrag() {
        const handle = this.bottomSheet?.querySelector('.sheet-handle');
        if (!handle) return;
        
        let startY = 0;
        let startHeight = 0;
        let isDragging = false;
        
        const onMouseMove = (e) => {
            if (!isDragging) return;
            const deltaY = startY - (e.type === 'touchmove' ? e.touches[0].clientY : e.clientY);
            const newHeight = Math.min(
                this.sheetFullHeight,
                Math.max(this.sheetPeekHeight, startHeight + deltaY)
            );
            this._setSheetHeight(newHeight);
        };
        
        const onMouseUp = () => {
            isDragging = false;
            document.removeEventListener('mousemove', onMouseMove);
            document.removeEventListener('mouseup', onMouseUp);
            document.removeEventListener('touchmove', onMouseMove);
            document.removeEventListener('touchend', onMouseUp);
            
            // Snap to nearest state
            this._snapSheet();
        };
        
        handle.addEventListener('mousedown', (e) => {
            isDragging = true;
            startY = e.clientY;
            startHeight = this.bottomSheet.offsetHeight;
            document.addEventListener('mousemove', onMouseMove);
            document.addEventListener('mouseup', onMouseUp);
        });
        
        handle.addEventListener('touchstart', (e) => {
            isDragging = true;
            startY = e.touches[0].clientY;
            startHeight = this.bottomSheet.offsetHeight;
            document.addEventListener('touchmove', onMouseMove, { passive: false });
            document.addEventListener('touchend', onMouseUp);
        }, { passive: false });
        
        // Click on handle to toggle
        handle.addEventListener('click', (e) => {
            if (e.target === handle || e.target === handle.querySelector('span')) {
                this._toggleSheet();
            }
        });
    }
    
    _setSheetHeight(height) {
        if (!this.bottomSheet) return;
        this.bottomSheet.style.height = `${height}px`;
        this.bottomSheet.style.transform = 'translateY(0)';
    }
    
    _snapSheet() {
        const height = this.bottomSheet.offsetHeight;
        const thresholds = {
            peek: this.sheetPeekHeight + (this.sheetHalfHeight - this.sheetPeekHeight) / 2,
            half: this.sheetHalfHeight + (this.sheetFullHeight - this.sheetHalfHeight) / 2,
        };
        
        let targetState = 'full';
        if (height < thresholds.peek) targetState = 'peek';
        else if (height < thresholds.half) targetState = 'half';
        
        this._animateToState(targetState);
    }
    
    _animateToState(state) {
        const heights = {
            peek: this.sheetPeekHeight,
            half: this.sheetHalfHeight,
            full: this.sheetFullHeight,
        };
        
        this.bottomSheet.style.transition = 'height 0.3s cubic-bezier(0.4, 0, 0.2, 1)';
        this._setSheetHeight(heights[state]);
        this.sheetState = state;
        
        // Update handle indicator
        this._updateHandleIndicator(state);
    }
    
    _updateHandleIndicator(state) {
        const handle = this.bottomSheet?.querySelector('.sheet-handle span');
        if (!handle) return;
        
        const icons = {
            peek: '⬆️',
            half: '⬆️',
            full: '⬇️',
        };
        handle.style.transform = state === 'full' ? 'rotate(180deg)' : 'rotate(0deg)';
    }
    
    _toggleSheet() {
        const states = ['peek', 'half', 'full'];
        const currentIndex = states.indexOf(this.sheetState);
        const nextState = states[(currentIndex + 1) % states.length];
        this._animateToState(nextState);
    }
    
    openSheet(state = 'half') {
        this.bottomSheet.classList.add('open');
        this._animateToState(state);
    }
    
    closeSheet() {
        this.bottomSheet.classList.remove('open');
        this.bottomSheet.style.transition = 'transform 0.3s cubic-bezier(0.4, 0, 0.2, 1)';
        this.bottomSheet.style.transform = 'translateY(100%)';
        this.sheetState = 'closed';
        this.currentWaterbody = null;
    }
    
    _onResize() {
        // Recalculate sheet heights
        this.sheetHalfHeight = window.innerHeight * 0.5;
        this.sheetFullHeight = window.innerHeight * 0.85;
        
        // Update sheet if open
        if (this.sheetState !== 'closed') {
            const heights = {
                peek: this.sheetPeekHeight,
                half: this.sheetHalfHeight,
                full: this.sheetFullHeight,
            };
            this._setSheetHeight(heights[this.sheetState]);
        }
    }
    
    // ==================== Theme ====================
    
    _loadTheme() {
        const saved = localStorage.getItem('aquatwin_theme');
        const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
        const theme = saved || (prefersDark ? 'dark' : 'light');
        this._applyTheme(theme);
    }
    
    _toggleTheme() {
        const current = document.documentElement.classList.contains('dark') ? 'light' : 'dark';
        this._applyTheme(current);
    }
    
    _applyTheme(theme) {
        if (theme === 'dark') {
            document.documentElement.classList.add('dark');
            this.themeToggle.querySelector('.sun-icon')?.style.setProperty('display', 'block');
            this.themeToggle.querySelector('.moon-icon')?.style.setProperty('display', 'none');
        } else {
            document.documentElement.classList.remove('dark');
            this.themeToggle.querySelector('.sun-icon')?.style.setProperty('display', 'none');
            this.themeToggle.querySelector('.moon-icon')?.style.setProperty('display', 'block');
        }
        localStorage.setItem('aquatwin_theme', theme);
    }
    
    // ==================== Location ====================
    
    _requestLocation() {
        if (!navigator.geolocation) {
            this.showToast('Geolocation not supported', 'error');
            return;
        }
        
        this.showLoading('Getting location...');
        
        navigator.geolocation.getCurrentPosition(
            (position) => {
                const { latitude, longitude } = position.coords;
                this.hideLoading();
                
                // Center map and drop pin (triggers complete 5-yr pin report)
                window.aquaTwinMap.setView(latitude, longitude, 12);
                window.aquaTwinMap.placePin(latitude, longitude);
            },
            (error) => {
                this.hideLoading();
                this.showToast('Location access denied', 'error');
            },
            { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
        );
    }
    
    // ==================== Search ====================
    
    _handleSearch() {
        const query = this.searchInput.value.trim();
        if (!query) {
            this._hideSearchSuggestions();
            return;
        }
        
        this._showSearchSuggestions();
        
        // Debounced API search
        clearTimeout(this._searchTimeout);
        this._searchTimeout = setTimeout(() => {
            window.aquaTwinAPI.search({ query, limit: 10 })
                .then(result => this._renderSearchSuggestions(result.waterbodies))
                .catch(() => this._renderSearchSuggestions([]));
        }, 300);
    }
    
    _showSearchSuggestions() {
        this.searchSuggestions.classList.add('active');
    }
    
    _hideSearchSuggestions() {
        this.searchSuggestions.classList.remove('active');
    }
    
    _renderSearchSuggestions(waterbodies) {
        if (!waterbodies.length) {
            this.searchSuggestions.innerHTML = '<div class="suggestion-item">No results found</div>';
            return;
        }
        
        this.searchSuggestions.innerHTML = waterbodies.map(wb => `
            <div class="suggestion-item" data-id="${wb.id}" role="option">
                <svg class="suggestion-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M12 2C12 2 12 24 12 24S12 2 12 2Z"></path>
                    <circle cx="12" cy="14" r="4" fill="#e74c3c"></circle>
                </svg>
                <div class="suggestion-text">
                    ${wb.name}
                    <span class="suggestion-meta">${wb.district}, ${wb.state} · ${wb.water_body_type}</span>
                </div>
            </div>
        `).join('');
        
        // Add click handlers
        this.searchSuggestions.querySelectorAll('.suggestion-item').forEach(item => {
            item.addEventListener('click', () => {
                const wbId = item.dataset.id;
                this.searchInput.value = '';
                this._hideSearchSuggestions();
                window.dispatchEvent(new CustomEvent('waterbodySelect', { detail: { waterbodyId: wbId } }));
            });
        });
    }
    
    _handleSearchKeydown(e) {
        if (e.key === 'Enter') {
            e.preventDefault();
            const firstItem = this.searchSuggestions.querySelector('.suggestion-item');
            if (firstItem) firstItem.click();
        } else if (e.key === 'Escape') {
            this._hideSearchSuggestions();
            this.searchInput.blur();
        }
    }
    
    // ==================== Draw Mode ====================
    
    _toggleDrawMode() {
        if (this.drawMode) {
            window.aquaTwinMap.disableDrawing();
            this.drawBtn.classList.remove('active');
            this.drawMode = null;
            this.showToast('Drawing disabled', 'info');
        } else {
            const mode = confirm('Draw polygon (OK) or rectangle (Cancel)?') ? 'polygon' : 'rectangle';
            window.aquaTwinMap.enableDrawing(mode);
            this.drawBtn.classList.add('active');
            this.drawMode = mode;
            this.showToast(`Drawing mode: ${mode}. Click to add points.`, 'info');
        }
    }
    
    // ==================== Tab Management ====================
    
    _switchTab(tabName) {
        this.activeTab = tabName;
        
        this.tabButtons.forEach(btn => {
            btn.classList.toggle('active', btn.dataset.tab === tabName);
        });
        
        this.tabPanels.forEach(panel => {
            panel.classList.toggle('active', panel.id === `tab-${tabName}`);
        });
        
        // Trigger chart resize for visible charts
        setTimeout(() => {
            window.aquaTwinCharts?.handleResize();
        }, 100);
    }
    
    // ==================== Loading ====================
    
    showLoading(text = 'Loading...') {
        this.loadingText.textContent = text;
        this.loadingOverlay.hidden = false;
    }
    
    hideLoading() {
        this.loadingOverlay.hidden = true;
    }
    
    // ==================== Toasts ====================
    
    showToast(message, type = 'info', duration = 4000) {
        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        toast.innerHTML = `
            <span>${message}</span>
            <button class="toast-close" aria-label="Dismiss">&times;</button>
        `;
        
        toast.querySelector('.toast-close').addEventListener('click', () => this._removeToast(toast));
        
        this.toastContainer.appendChild(toast);
        this.toasts.push(toast);
        
        // Auto remove
        setTimeout(() => this._removeToast(toast), duration);
    }
    
    _removeToast(toast) {
        if (!toast.parentNode) return;
        toast.style.animation = 'slideIn 0.3s ease reverse';
        setTimeout(() => {
            toast.remove();
            this.toasts = this.toasts.filter(t => t !== toast);
        }, 300);
    }
    
    // ==================== Modals ====================
    
    showModal(title, content, actions = []) {
        const modal = document.createElement('div');
        modal.className = 'modal-overlay';
        modal.innerHTML = `
            <div class="modal">
                <div class="modal-header">
                    <h3 class="modal-title">${title}</h3>
                    <button class="modal-close" aria-label="Close">&times;</button>
                </div>
                <div class="modal-body">${content}</div>
                <div class="modal-footer">
                    ${actions.map(a => `<button class="btn ${a.class || 'btn-secondary'}" data-action="${a.action}">${a.label}</button>`).join('')}
                </div>
            </div>
        `;
        
        modal.querySelector('.modal-close').addEventListener('click', () => this.closeModal(modal));
        modal.addEventListener('click', (e) => {
            if (e.target === modal) this.closeModal(modal);
        });
        
        actions.forEach(a => {
            modal.querySelector(`[data-action="${a.action}"]`).addEventListener('click', () => {
                a.handler?.();
                this.closeModal(modal);
            });
        });
        
        document.body.appendChild(modal);
        return modal;
    }
    
    closeModal(modal) {
        modal.style.animation = 'fadeIn 0.2s ease reverse';
        setTimeout(() => modal.remove(), 200);
    }
    
    // ==================== Layer Picker ====================
    
    _showLayerPicker() {
        const layers = [
            { id: 'street', label: 'Streets', icon: '🗺️' },
            { id: 'satellite', label: 'Satellite', icon: '🛰️' },
            { id: 'wqi', label: 'WQI Colors', icon: '🎨' },
            { id: 'anomalies', label: 'Anomalies', icon: '🚨' },
        ];
        
        const content = layers.map(l => `
            <label class="layer-option ${l.id === window.aquaTwinMap.currentLayer ? 'active' : ''}" data-layer="${l.id}">
                <input type="radio" name="layer" value="${l.id}" ${l.id === window.aquaTwinMap.currentLayer ? 'checked' : ''}>
                <span class="layer-icon">${l.icon}</span>
                <span class="layer-label">${l.label}</span>
            </label>
        `).join('');
        
        const modal = this.showModal('Map Layers', `
            <div class="layer-picker">${content}</div>
        `, [
            { label: 'Apply', class: 'btn-primary', action: 'apply', handler: () => {
                const selected = document.querySelector('input[name="layer"]:checked');
                if (selected) window.aquaTwinMap.setLayer(selected.value);
            }},
        ]);
        
        // Update active state on click
        modal.querySelectorAll('.layer-option').forEach(opt => {
            opt.addEventListener('click', () => {
                modal.querySelectorAll('.layer-option').forEach(o => o.classList.remove('active'));
                opt.classList.add('active');
                opt.querySelector('input').checked = true;
            });
        });
    }
    
    // ==================== India & Bengaluru WQI Directory ====================

    async showWQIDirectory(options = {}) {
        this.openSheet('half');
        this.sheetContent.innerHTML = '<div class="loading-placeholder">Loading India-wide & Bengaluru 5-year WQI reports (plus live OSM water bodies)...</div>';
        try {
            const center = window.aquaTwinMap?.getCenter?.();
            const lat = options.lat ?? center?.lat ?? 12.9716;
            const lng = options.lng ?? center?.lng ?? 77.5946;
            const res = await window.aquaTwinAPI.getWQIDirectory({
                lat,
                lng,
                years: 5,
                search: options.search || '',
                waterBodyType: options.waterBodyType || 'all',
                includeInternet: true,
            });
            this._latestWQIDirectory = res;
            this._renderWQIDirectory(res, options);
        } catch (err) {
            this.sheetContent.innerHTML = `<div class="error-state">Failed to load WQI directory: ${err.message}</div>`;
        }
    }

    _renderWQIDirectory(res, options = {}) {
        const rows = res.waterbodies || [];
        const blrCount = rows.filter(r => (r.district || '').toLowerCase().includes('bengaluru') || r.distance_km <= 35).length;
        const bwCount = rows.filter(r => r.water_body_type === 'borewell' || r.water_body_type === 'groundwater').length;
        const inetCount = rows.filter(r => r.source.includes('OSM') || r.source.includes('Water Quality Portal')).length;

        this.sheetContent.innerHTML = `
            <div class="waterbody-details">
                <div class="waterbody-header">
                    <div>
                        <small style="color:var(--primary);font-weight:700;">🇮🇳 ALL-INDIA & BENGALURU · 5-YEAR WQI DIRECTORY</small>
                        <h2>${res.total} Water Bodies & Borewells</h2>
                    </div>
                    <button class="btn btn-secondary btn-sm" onclick="window.ui.focusBengaluruWQI()">📍 Focus Bengaluru</button>
                </div>
                <div class="summary-cards">
                    <div class="summary-card"><strong>${res.total}</strong> Total Sites</div>
                    <div class="summary-card"><strong>${blrCount}</strong> Near Pin/BLR</div>
                    <div class="summary-card"><strong>${bwCount}</strong> Borewells</div>
                    <div class="summary-card"><strong>${inetCount}</strong> Live Internet</div>
                </div>
                <div class="treatment-controls">
                    <input id="wqi-dir-search" class="form-input" style="flex:1;" placeholder="Search city, lake, river, borewell..." value="${options.search || ''}" />
                    <select id="wqi-dir-type" class="form-select">
                        <option value="all" ${(!options.waterBodyType || options.waterBodyType === 'all') ? 'selected' : ''}>All Types</option>
                        <option value="surface" ${options.waterBodyType === 'surface' ? 'selected' : ''}>Lakes & Rivers</option>
                        <option value="borewell" ${options.waterBodyType === 'borewell' ? 'selected' : ''}>Borewells</option>
                    </select>
                    <button class="btn btn-primary btn-sm" onclick="window.ui.applyWQIDirectoryFilter()">Filter</button>
                </div>
                <div id="wqi-dir-chart" class="chart-container"></div>
                <div class="table-container">
                    <table class="data-table">
                        <thead><tr><th>Water Body / Borewell</th><th>Location</th><th>Type</th><th>5-Yr WQI</th><th>Verdict</th><th>Worst Params</th><th>Source</th></tr></thead>
                        <tbody>
                            ${rows.map(r => `
                                <tr>
                                    <td><strong><a href="#" onclick="event.preventDefault(); window.ui.openDirectoryItem('${r.id}', ${r.latitude}, ${r.longitude}, ${r.record_count_5yr > 0}, '${r.water_body_type}');">${r.name}</a></strong></td>
                                    <td>${r.district || '-'}${r.state ? ', ' + r.state : ''} (${r.distance_km.toFixed(1)} km)</td>
                                    <td>${r.water_body_type}</td>
                                    <td><strong>${r.wqi_5yr ?? 'N/A'}</strong> (${r.wqi_category || '-'})</td>
                                    <td>${r.verdict_5yr || '-'}</td>
                                    <td>${(r.worst_contaminants || []).join(', ') || '-'}</td>
                                    <td><span class="badge badge-${r.tier}">${r.source}</span></td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            </div>
        `;

        const chartData = rows.filter(r => r.wqi_5yr != null).slice(0, 15).map(r => ({
            waterbody_id: r.name,
            wqi: r.wqi_5yr,
        }));
        if (chartData.length) {
            setTimeout(() => {
                window.aquaTwinCharts?.createRankingChart('wqi-dir-chart', chartData, {
                    title: 'Top Nearby 5-Year WQI Comparison (Lower = Cleaner)',
                });
            }, 60);
        }
    }

    focusBengaluruWQI() {
        window.aquaTwinMap?.setView(12.9716, 77.5946, 11);
        const searchEl = document.getElementById('wqi-dir-search');
        if (searchEl) searchEl.value = 'Bengaluru';
        this.applyWQIDirectoryFilter('Bengaluru', 'all');
    }

    applyWQIDirectoryFilter(overrideSearch = null, overrideType = null) {
        const search = (overrideSearch !== null ? overrideSearch : (document.getElementById('wqi-dir-search')?.value || '')).trim();
        const waterBodyType = overrideType !== null ? overrideType : (document.getElementById('wqi-dir-type')?.value || 'all');

        if (this._latestWQIDirectory?.waterbodies) {
            const q = search.toLowerCase();
            const filtered = this._latestWQIDirectory.waterbodies.filter(r => {
                const matchText = !q
                    || (r.name || '').toLowerCase().includes(q)
                    || (r.state || '').toLowerCase().includes(q)
                    || (r.district || '').toLowerCase().includes(q)
                    || (r.source || '').toLowerCase().includes(q);
                let matchType = true;
                if (waterBodyType === 'surface') {
                    matchType = r.water_body_type !== 'borewell' && r.water_body_type !== 'groundwater';
                } else if (waterBodyType === 'borewell') {
                    matchType = r.water_body_type === 'borewell' || r.water_body_type === 'groundwater';
                }
                return matchText && matchType;
            });
            this._renderWQIDirectory({
                ...this._latestWQIDirectory,
                total: filtered.length,
                waterbodies: filtered,
            }, { search, waterBodyType });
            return;
        }
        this.showWQIDirectory({ search, waterBodyType, includeInternet: false });
    }

    openDirectoryItem(id, lat, lng, hasMonitoredRecords, wbType) {
        if (hasMonitoredRecords) {
            window.dispatchEvent(new CustomEvent('waterbodySelect', { detail: { waterbodyId: id } }));
        } else {
            window.aquaTwinMap?.setView(lat, lng, 13);
            this.showPinReport(lat, lng, { preferType: wbType });
        }
    }

    // ==================== Pin 5-Year Complete Report ====================

    async showPinReport(lat, lng, options = {}) {
        this.openSheet('half');
        this.sheetContent.innerHTML = `
            <div class="loading-placeholder">
                <p><strong>📍 Gathering 5-Year Intelligence & Internet Data...</strong></p>
                <p style="font-size:0.85em;opacity:0.8;">Querying OSM waterbodies & borewells, WQP, Open-Meteo 5-yr climate, Sentinel-2, and all monitored stations (${lat.toFixed(4)}, ${lng.toFixed(4)})</p>
            </div>
        `;

        try {
            const report = await window.aquaTwinAPI.getPinReport(lat, lng, 5, options);
            this._latestPinReport = report;
            this._latestPinOptions = options;
            window.aquaTwinMap?.showPinDiscoveries(report.internet_waterbodies || [], report.internet_borewells || []);
            this._renderPinReport(report);
            this._switchTab('pin-summary');
        } catch (err) {
            console.error('Pin report failed:', err);
            this.sheetContent.innerHTML = `
                <div class="error-state" style="padding:16px;">
                    <p><strong>Failed to load pinned location report:</strong> ${err.message}</p>
                    <button class="btn btn-primary btn-sm" onclick="window.ui.showPinReport(${lat}, ${lng})">Retry Pin Analysis</button>
                </div>
            `;
        }
    }

    _renderPinReport(report) {
        const wb = report.target_waterbody;
        const typeConfig = window.AQUATWIN_CONFIG?.WATER_BODY_TYPE?.[wb.water_body_type] || {};
        const verdictConfig = window.AQUATWIN_CONFIG?.VERDICT?.[report.verdict?.verdict] || {};
        const allParams = this._getOrderedAllParameters(report.verdict?.details, report.contaminant_report?.parameters);

        this.sheetContent.innerHTML = `
            <div class="waterbody-details">
                <div class="waterbody-header">
                    <div>
                        <small style="color:var(--primary);font-weight:700;">📍 DROPPED PIN · ${report.years}-YEAR COMPLETE REPORT</small>
                        <h2>${wb.name}</h2>
                        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:4px;">
                            <span class="badge" style="background:${typeConfig.color || '#2c5f8a'};color:white">${typeConfig.icon || ''} ${typeConfig.label || wb.water_body_type}</span>
                            <span class="badge badge-${report.match_type === 'direct_station' ? 'measured' : 'interpolated'}">${report.match_type.replace(/_/g, ' ')}</span>
                        </div>
                    </div>
                    <div class="verdict-badge verdict-${report.verdict?.verdict}" style="font-size:0.9rem;padding:6px 12px;">
                        ${verdictConfig.icon || ''} ${verdictConfig.label || report.verdict?.verdict}
                    </div>
                </div>

                <div class="tabs" role="tablist">
                    <button class="tab-btn active" data-tab="pin-summary" role="tab">Summary</button>
                    <button class="tab-btn" data-tab="pin-contam" role="tab">Water Parameters (${allParams.length})</button>
                    <button class="tab-btn" data-tab="pin-reference" role="tab">All Water & Borewells (${report.reference_waterbodies.length})</button>
                    <button class="tab-btn" data-tab="pin-health" role="tab">Health & Treatment</button>
                    <button class="tab-btn" data-tab="pin-internet" role="tab">Internet Sources</button>
                </div>

                ${this._renderPinSummaryTab(report)}
                ${this._renderPinContamGeochemTab(report)}
                ${this._renderPinReferenceTab(report)}
                ${this._renderPinHealthTreatmentTab(report)}
                ${this._renderPinInternetTab(report)}
            </div>
        `;

        this.tabButtons = document.querySelectorAll('.tab-btn');
        this.tabPanels = document.querySelectorAll('.tab-panel');
        this._initTabListeners();
    }

    _renderPinSummaryTab(report) {
        const wb = report.target_waterbody;
        const verdictConfig = window.AQUATWIN_CONFIG?.VERDICT?.[report.verdict?.verdict] || {};
        const previewUrl = window.aquaTwinAPI.getPinReportPreviewUrl(report.lat, report.lng, report.years, this._latestPinOptions || {});
        const downloadUrl = window.aquaTwinAPI.getPinReportDownloadUrl(report.lat, report.lng, report.years, this._latestPinOptions || {});
        const isBorewell = wb.water_body_type === 'borewell' || wb.water_body_type === 'groundwater';

        return `
            <div class="tab-panel active" id="tab-pin-summary">
                <p style="font-size:0.85em;margin-bottom:8px;"><strong>Location:</strong> ${report.place_name} (${report.lat.toFixed(5)}, ${report.lng.toFixed(5)})</p>
                <div class="meta-grid">
                    <div class="meta-item"><strong>${report.years}-Yr WQI</strong><span>${report.wqi?.wqi ?? 'N/A'} (${report.wqi?.category ?? 'N/A'})</span></div>
                    <div class="meta-item"><strong>Params Judged</strong><span>${report.verdict?.parameters_checked ?? 0} checked (${report.verdict?.parameters_exceeding ?? 0} exceeding)</span></div>
                    <div class="meta-item"><strong>Corpus Refs</strong><span>${report.reference_summary.total_corpus_stations || 0} (${report.reference_summary.borewells_count || 0} borewells)</span></div>
                    <div class="meta-item"><strong>Internet Found</strong><span>${report.reference_summary.internet_waterbodies_count || 0} water, ${report.reference_summary.internet_borewells_count || 0} borewells</span></div>
                    <div class="meta-item"><strong>5-Yr Climate</strong><span>${report.climate_5yr?.mean_temperature_c != null ? `${report.climate_5yr.mean_temperature_c}°C, ${report.climate_5yr.annual_rainfall_mm} mm/yr` : 'Offline / N/A'}</span></div>
                </div>
                <p class="plain-language">${report.verdict?.plain_language || ''}</p>
                ${report.verdict?.reasons?.length ? `
                    <div class="key-finding" style="border-left-color:var(--danger,#dc3545);">
                        <strong>Why Judged ${verdictConfig.label || report.verdict.verdict}:</strong><br>
                        ${report.verdict.reasons.slice(0, 4).join(' · ')}
                    </div>
                ` : ''}
                ${report.interpolation_sources?.length ? `
                    <div class="key-finding"><strong>Data / Interpolation Basis:</strong><br>${report.interpolation_sources.join(' · ')}</div>
                ` : ''}
                ${report.satellite_summary?.mean_turbidity_ntu != null ? `
                    <p style="font-size:0.82em;color:var(--gray-700);"><strong>Sentinel-2 (${report.years} yr, ${report.satellite_summary.observations} obs):</strong> NDWI ${report.satellite_summary.mean_ndwi}, Turbidity ~${report.satellite_summary.mean_turbidity_ntu} NTU, Chl-a ~${report.satellite_summary.mean_chlorophyll_ugl} µg/L</p>
                ` : ''}
                <div class="sheet-actions">
                    <button class="btn btn-primary" onclick="window.ui._switchTab('pin-contam')">🔬 View All Judged Parameters (${Object.keys(report.verdict?.details || {}).length})</button>
                    <a class="btn btn-secondary" href="${downloadUrl}" target="_blank" download>📄 Download 5-Yr PDF</a>
                    <a class="btn btn-secondary" href="${previewUrl}" target="_blank">👁️ Preview Full HTML</a>
                    <button class="btn btn-secondary" onclick="window.ui.showPinReport(${report.lat}, ${report.lng}, { preferType: '${isBorewell ? 'lake' : 'borewell'}' })">
                        ${isBorewell ? '🏞️ Switch to Surface Water' : '🚰 Analyze as Borewell'}
                    </button>
                </div>
            </div>
        `;
    }

    _renderPinReferenceTab(report) {
        const s = report.reference_summary || {};
        return `
            <div class="tab-panel" id="tab-pin-reference">
                <div class="summary-cards">
                    <div class="summary-card"><strong>${s.mean_wqi_all_5yr ?? 'N/A'}</strong> Avg WQI (All)</div>
                    <div class="summary-card"><strong>${s.mean_wqi_surface_5yr ?? 'N/A'}</strong> Surface Avg</div>
                    <div class="summary-card"><strong>${s.mean_wqi_borewells_5yr ?? 'N/A'}</strong> Borewell Avg</div>
                </div>
                <div class="treatment-controls">
                    <select id="pin-ref-filter" class="form-select" onchange="window.ui.filterPinReferenceTable(this.value)">
                        <option value="all">All Water Bodies & Borewells (${report.reference_waterbodies.length})</option>
                        <option value="surface">Lakes, Rivers & Reservoirs</option>
                        <option value="borewell">Borewells & Groundwater</option>
                        <option value="internet">Live Internet (OSM / WQP)</option>
                    </select>
                </div>
                <div class="table-container">
                    <table class="data-table" id="pin-ref-table">
                        <thead><tr><th>Name</th><th>Type</th><th>Dist</th><th>Source</th><th>5-Yr WQI</th><th>Verdict</th><th>Worst Params</th></tr></thead>
                        <tbody>
                            ${this._buildPinReferenceRows(report.reference_waterbodies, 'all')}
                        </tbody>
                    </table>
                </div>
            </div>
        `;
    }

    _buildPinReferenceRows(refs, filter) {
        const filtered = refs.filter(r => {
            if (filter === 'borewell') return r.water_body_type === 'borewell' || r.water_body_type === 'groundwater';
            if (filter === 'surface') return r.water_body_type !== 'borewell' && r.water_body_type !== 'groundwater';
            if (filter === 'internet') return r.source.includes('OSM') || r.source.includes('Water Quality Portal');
            return true;
        });
        if (!filtered.length) return '<tr><td colspan="7">No matching water bodies or borewells found.</td></tr>';
        return filtered.map(r => {
            const clickAction = r.record_count_5yr > 0
                ? `window.dispatchEvent(new CustomEvent('waterbodySelect', {detail:{waterbodyId:'${r.id}'}}))`
                : `window.ui.showPinReport(${r.latitude}, ${r.longitude}, { preferType: '${r.water_body_type}' })`;
            const clickable = `<a href="#" onclick="event.preventDefault(); ${clickAction};">${r.name}</a>`;
            return `
                <tr>
                    <td><strong>${clickable}</strong></td>
                    <td>${r.water_body_type}</td>
                    <td>${r.distance_km.toFixed(1)} km</td>
                    <td>${r.source}</td>
                    <td>${r.wqi_5yr != null ? `${r.wqi_5yr} (${r.wqi_category})` : 'N/A'}</td>
                    <td>${r.verdict_5yr || '-'}</td>
                    <td>${(r.worst_contaminants || []).join(', ') || '-'}</td>
                </tr>
            `;
        }).join('');
    }

    filterPinReferenceTable(filter) {
        const tbody = document.querySelector('#pin-ref-table tbody');
        if (tbody && this._latestPinReport) {
            tbody.innerHTML = this._buildPinReferenceRows(this._latestPinReport.reference_waterbodies, filter);
        }
    }

    filterPinParametersTable(filter) {
        const tbody = document.querySelector('#pin-params-table tbody');
        if (tbody && this._latestPinReport) {
            const allParams = this._getOrderedAllParameters(
                this._latestPinReport.verdict?.details,
                this._latestPinReport.contaminant_report?.parameters
            );
            tbody.innerHTML = this._buildAllParameterRows(allParams, filter);
        }
    }

    filterStationParametersTable(filter) {
        const tbody = document.querySelector('#station-params-table tbody');
        if (tbody && this._latestDetailsData) {
            const allParams = this._getOrderedAllParameters(
                this._latestDetailsData.verdict?.details,
                this._latestDetailsData.contaminants?.parameters
            );
            tbody.innerHTML = this._buildAllParameterRows(allParams, filter);
        }
    }

    _renderPinContamGeochemTab(report) {
        const allParams = this._getOrderedAllParameters(report.verdict?.details, report.contaminant_report?.parameters);
        const exceedingCount = allParams.filter(p => p.status === 'exceeds_limit').length;
        const safeCount = allParams.length - exceedingCount;
        const geochem = report.geochem;
        return `
            <div class="tab-panel" id="tab-pin-contam">
                <h4>${report.years}-Year Water Parameters & Judgment Standards (${allParams.length} Evaluated)</h4>
                <div class="summary-cards">
                    <div class="summary-card"><strong>${allParams.length}</strong> Checked</div>
                    <div class="summary-card"><strong>${exceedingCount}</strong> Exceeding</div>
                    <div class="summary-card"><strong>${safeCount}</strong> Within Limit</div>
                </div>
                <div class="key-finding" style="font-size:0.82em;margin-bottom:8px;">
                    <strong>How AquaTwin Judges Water:</strong> Evaluates all physicochemical, heavy metal & microbiological indicators across the 5-tier hierarchy:
                    <strong>Drinking</strong> (BIS IS 10500) &rarr; <strong>Bathing</strong> (CPCB Class B) &rarr; <strong>Irrigation</strong> &rarr; <strong>Fishing</strong> &rarr; <strong>Not Usable</strong>.
                </div>
                <div class="treatment-controls">
                    <select class="form-select" onchange="window.ui.filterPinParametersTable(this.value)">
                        <option value="all">All Judged Parameters (${allParams.length})</option>
                        <option value="exceeding">Exceeding Limits Only (${exceedingCount})</option>
                        <option value="safe">Within Safe Limit Only (${safeCount})</option>
                    </select>
                </div>
                <div class="table-container">
                    <table class="data-table" id="pin-params-table">
                        <thead><tr><th>Parameter</th><th>5-Yr Mean</th><th>Min &ndash; Max</th><th>Drinking</th><th>Bathing</th><th>Irrigation</th><th>Fishing</th><th>Exceed</th><th>Trend</th><th>Status</th></tr></thead>
                        <tbody>
                            ${this._buildAllParameterRows(allParams, 'all')}
                        </tbody>
                    </table>
                </div>
                <h4 style="margin-top:12px;">Geochemical Speciation & Findings</h4>
                ${(geochem?.key_findings || []).map(f => `<div class="key-finding">${f}</div>`).join('') || '<p>No geochemical findings.</p>'}
            </div>
        `;
    }

    _renderPinHealthTreatmentTab(report) {
        const h = report.health || {};
        const t = report.treatment;
        const adultRisk = (h.overall_risk_adult || 'unknown').toUpperCase();
        const childRisk = (h.overall_risk_child || 'unknown').toUpperCase();
        const adultHi = h.cumulative_hq_adult != null ? h.cumulative_hq_adult.toFixed(3) : 'N/A';
        const childHi = h.cumulative_hq_child != null ? h.cumulative_hq_child.toFixed(3) : 'N/A';
        return `
            <div class="tab-panel" id="tab-pin-health">
                <h4>USEPA Health Risk (${report.years}-Yr Basis)</h4>
                <div class="summary-cards">
                    <div class="summary-card"><strong>${adultRisk}</strong> Adult HI: ${adultHi}</div>
                    <div class="summary-card"><strong>${childRisk}</strong> Child HI: ${childHi}</div>
                </div>
                ${h.priority_contaminants?.length ? `<p><strong>Priority Risk Contaminants:</strong> ${h.priority_contaminants.join(', ')}</p>` : ''}
                <h4>Recommended Treatment Design</h4>
                ${t ? this._renderTreatmentBody(t) : '<p>No treatment required.</p>'}
            </div>
        `;
    }

    _renderPinInternetTab(report) {
        const statuses = report.internet_sources_status || [];
        return `
            <div class="tab-panel" id="tab-pin-internet">
                <h4>Live Internet Data Sources Status</h4>
                <div class="summary-cards">
                    ${statuses.map(s => `
                        <div class="summary-card">
                            <strong>${s.source}</strong><br>
                            <span class="${s.status === 'ok' ? 'within' : ''}">${s.status.toUpperCase()}</span> (${s.items_found})<br>
                            <small>${s.note || ''}</small>
                        </div>
                    `).join('')}
                </div>
                <h4>OSM / WQP Surface Water Bodies Nearby (${report.internet_waterbodies?.length || 0})</h4>
                <ul>${(report.internet_waterbodies || []).slice(0, 12).map(w => `<li><strong>${w.name}</strong> (${w.water_body_type}) · ${w.distance_km} km · ${w.source}</li>`).join('') || '<li>None discovered in radius</li>'}</ul>
                <h4>OSM Borewells & Water Wells Nearby (${report.internet_borewells?.length || 0})</h4>
                <ul>${(report.internet_borewells || []).slice(0, 12).map(b => `<li><strong>🚰 ${b.name}</strong> · ${b.distance_km} km · ${b.source}</li>`).join('') || '<li>None mapped in OSM within radius (regional CGWB borewells included in 5-yr reference tab)</li>'}</ul>
            </div>
        `;
    }

    // ==================== Waterbody Details ====================
    
    async showWaterbodyDetails(waterbody) {
        if (!waterbody?.id) return;
        if (this._loadingWaterbodyId === waterbody.id) return;
        this._loadingWaterbodyId = waterbody.id;
        this._detailsRequestSeq = (this._detailsRequestSeq || 0) + 1;
        const reqSeq = this._detailsRequestSeq;

        this.currentWaterbody = waterbody;
        this.openSheet('half');
        
        // Show loading in sheet
        this.sheetContent.innerHTML = '<div class="loading-placeholder">Loading waterbody intelligence...</div>';
        
        try {
            const safe = (p) => p.catch(err => {
                console.warn('Partial endpoint failure:', err.message);
                return null;
            });
            // Fetch fast diagnostic endpoints first so Overview, WQI & all parameters appear immediately
            const [
                verdict,
                contaminants,
                geochem,
                health,
                bloom,
                anomalies,
                sources,
                wqi,
                ranking,
                scenarios,
            ] = await Promise.all([
                safe(window.aquaTwinAPI.getUsabilityVerdict(waterbody.id)),
                safe(window.aquaTwinAPI.getContaminantReport(waterbody.id)),
                safe(window.aquaTwinAPI.getGeochemicalExplanation(waterbody.id)),
                safe(window.aquaTwinAPI.getHealthRisk(waterbody.id)),
                safe(window.aquaTwinAPI.getBloomRisk(waterbody.id)),
                safe(window.aquaTwinAPI.getAnomalies(waterbody.id)),
                safe(window.aquaTwinAPI.getPollutionSources(waterbody.id)),
                safe(window.aquaTwinAPI.getWQI(waterbody.id)),
                safe(window.aquaTwinAPI.getRanking('district', waterbody.district, 'arithmetic', waterbody.state)),
                safe(window.aquaTwinAPI.getWhatIfScenarios()),
            ]);

            if (reqSeq !== this._detailsRequestSeq) return;

            const defaultContam = contaminants?.worst_contaminants?.find(c =>
                ['fluoride', 'arsenate', 'arsenite', 'nitrate', 'lead', 'cadmium'].includes(c)
            ) || 'fluoride';
            const treatment = await safe(window.aquaTwinAPI.designTreatment(waterbody.id, defaultContam));

            if (reqSeq !== this._detailsRequestSeq) return;

            this._latestDetailsData = {
                waterbody,
                verdict,
                contaminants,
                geochem,
                forecast: null,
                treatment,
                health,
                bloom,
                anomalies,
                sources,
                wqi,
                ranking,
                scenarios,
            };
            this._renderWaterbodyDetails(this._latestDetailsData);
            this._switchTab('overview');

            // Load heavy SARIMA + XGBoost multi-parameter forecast in background
            safe(window.aquaTwinAPI.getForecast(waterbody.id, {
                parameters: 'ph,bod,nitrate,fluoride,dissolved_oxygen,turbidity',
                horizon_months: 12,
                timeoutMs: 60000,
            })).then(forecast => {
                if (reqSeq !== this._detailsRequestSeq || !forecast?.length) return;
                this._latestDetailsData.forecast = forecast;
                const fcTab = document.getElementById('tab-forecast');
                if (fcTab) {
                    const tmp = document.createElement('div');
                    tmp.innerHTML = this._renderForecastTab(forecast);
                    const newTab = tmp.firstElementChild;
                    if (fcTab.classList.contains('active')) newTab.classList.add('active');
                    fcTab.replaceWith(newTab);
                    this.tabPanels = document.querySelectorAll('.tab-panel');
                    this._renderForecastPayload(forecast[0]);
                }
            });
            
        } catch (err) {
            console.error('Failed to load waterbody details:', err);
            this.sheetContent.innerHTML = `<div class="error-state">Failed to load details: ${err.message}</div>`;
        } finally {
            if (this._loadingWaterbodyId === waterbody.id) {
                this._loadingWaterbodyId = null;
            }
        }
    }
    
    _renderWaterbodyDetails(data) {
        const { waterbody, verdict, contaminants, geochem, forecast, treatment, health, bloom, anomalies, sources, wqi, ranking, scenarios } = data;
        const allParamsCount = this._getOrderedAllParameters(verdict?.details, contaminants?.parameters).length;
        
        this.sheetContent.innerHTML = `
            <div class="waterbody-details">
                <div class="tabs" role="tablist">
                    <button class="tab-btn active" data-tab="overview" role="tab">Overview</button>
                    <button class="tab-btn" data-tab="verdict" role="tab">Verdict</button>
                    <button class="tab-btn" data-tab="contaminants" role="tab">All Parameters (${allParamsCount})</button>
                    <button class="tab-btn" data-tab="geochem" role="tab">Geochem</button>
                    <button class="tab-btn" data-tab="forecast" role="tab">Forecast</button>
                    <button class="tab-btn" data-tab="treatment" role="tab">Treatment</button>
                    <button class="tab-btn" data-tab="health" role="tab">Health</button>
                    <button class="tab-btn" data-tab="bloom" role="tab">Bloom</button>
                    <button class="tab-btn" data-tab="anomalies" role="tab">Anomalies</button>
                    <button class="tab-btn" data-tab="whatif" role="tab">What-If</button>
                    <button class="tab-btn" data-tab="ranking" role="tab">WQI Rank</button>
                    <button class="tab-btn" data-tab="report" role="tab">Report</button>
                </div>
                ${this._renderOverviewTab(waterbody, verdict, wqi)}
                ${this._renderVerdictTab(verdict)}
                ${this._renderContaminantsTab(contaminants, verdict)}
                ${this._renderGeochemTab(geochem)}
                ${this._renderForecastTab(forecast)}
                ${this._renderTreatmentTab(treatment, waterbody.id)}
                ${this._renderHealthTab(health)}
                ${this._renderBloomTab(bloom)}
                ${this._renderAnomaliesTab(anomalies, sources)}
                ${this._renderWhatIfTab(scenarios, waterbody.id)}
                ${this._renderRankingTab(ranking)}
                ${this._renderReportTab(waterbody.id)}
            </div>
        `;
        
        // Re-init tabs
        this.tabButtons = document.querySelectorAll('.tab-btn');
        this.tabPanels = document.querySelectorAll('.tab-panel');
        this._initTabListeners();
        this._renderDeferredCharts(data);
    }

    _initTabListeners() {
        this.tabButtons.forEach(btn => {
            btn.addEventListener('click', () => this._switchTab(btn.dataset.tab));
        });
    }

    _renderDeferredCharts(data) {
        setTimeout(() => {
            if (data.forecast?.length) {
                this._renderForecastPayload(data.forecast[0]);
            }
            if (data.bloom) {
                window.aquaTwinCharts?.createRiskGauge('bloom-gauge', data.bloom.probability, {
                    riskLevel: data.bloom.risk_level,
                    title: 'Algal Bloom Risk',
                });
            }
            if (data.treatment?.ranked_adsorbents?.length) {
                window.aquaTwinCharts?.createAdsorbentChart('treatment-binding-chart', data.treatment.ranked_adsorbents, {
                    recommended: data.treatment.recommended,
                });
                window.aquaTwinCharts?.createCostChart('treatment-cost-chart', data.treatment.ranked_adsorbents, {
                    recommended: data.treatment.recommended,
                });
            }
            if (data.ranking?.rankings?.length) {
                window.aquaTwinCharts?.createRankingChart('wqi-ranking-chart', data.ranking.rankings, {
                    title: `WQI Ranking (${data.ranking.region})`,
                });
            }
        }, 50);
    }
    
    _renderOverviewTab(waterbody, verdict, wqi) {
        const typeConfig = window.AQUATWIN_CONFIG?.WATER_BODY_TYPE?.[waterbody.water_body_type] || {};
        const verdictConfig = window.AQUATWIN_CONFIG?.VERDICT?.[verdict?.verdict] || {};
        
        return `
            <div class="tab-panel active" id="tab-overview">
                <div class="waterbody-header">
                    <div>
                        <h2>${waterbody.name}</h2>
                        <span class="badge" style="background:${typeConfig.color};color:white">${typeConfig.label}</span>
                    </div>
                    <div class="verdict-badge verdict-${verdict?.verdict}" style="font-size:1rem;padding:8px 16px;">
                        ${verdictConfig.icon} ${verdictConfig.label}
                    </div>
                </div>
                <div class="waterbody-meta">
                    <div class="meta-grid">
                        <div class="meta-item"><strong>WQI</strong><span>${wqi?.wqi || 'N/A'} (${wqi?.category || 'N/A'})</span></div>
                        <div class="meta-item"><strong>State/District</strong><span>${waterbody.state}, ${waterbody.district}</span></div>
                        <div class="meta-item"><strong>Basin</strong><span>${waterbody.basin || 'N/A'}</span></div>
                        <div class="meta-item"><strong>Parameters</strong><span>${waterbody.parameters_available?.length || 0}</span></div>
                        <div class="meta-item"><strong>Records</strong><span>${waterbody.record_count || 0}</span></div>
                        <div class="meta-item"><strong>Period</strong><span>${waterbody.data_start_year || 'N/A'} - ${waterbody.data_end_year || 'N/A'}</span></div>
                    </div>
                    <p class="plain-language">${verdict?.plain_language || 'Tap a tab for details'}</p>
                    <div class="sheet-actions">
                        <button class="btn btn-primary" onclick="window.ui.showPinReport(${waterbody.latitude}, ${waterbody.longitude}, { waterbodyId: '${waterbody.id}' })">📍 5-Yr Pin & Borewell Ref Report</button>
                        <button class="btn btn-secondary" onclick="window.ui.generateReport('${waterbody.id}')">📄 Generate PDF Report</button>
                        <button class="btn btn-secondary" onclick="window.ui.openHtmlPreview('${waterbody.id}')">👁️ Preview HTML</button>
                        <button class="btn btn-secondary" onclick="window.ui.shareWaterbody('${waterbody.id}')">🔗 Share</button>
                    </div>
                </div>
            </div>
        `;
    }
    
    _renderVerdictTab(verdict) {
        if (!verdict) return '<div class="tab-panel" id="tab-verdict"><p class="placeholder">No verdict data</p></div>';
        
        return `
            <div class="tab-panel" id="tab-verdict">
                <div class="verdict-card verdict-${verdict.verdict}">
                    <div class="verdict-main">${verdict.verdict.toUpperCase()}</div>
                    <div class="verdict-confidence confidence-${verdict.confidence}">Confidence: ${verdict.confidence}</div>
                    <p><strong>Parameters Checked:</strong> ${verdict.parameters_checked} | <strong>Exceeding:</strong> ${verdict.parameters_exceeding}</p>
                </div>
                ${verdict.reasons?.length ? `
                    <h4>Reasons for Exceedance:</h4>
                    <ul class="reason-list">
                        ${verdict.reasons.map(r => `<li>${r}</li>`).join('')}
                    </ul>
                ` : ''}
                <h4>Parameter Details</h4>
                <table class="data-table">
                    <thead><tr><th>Parameter</th><th>Mean</th><th>Limit</th><th>Status</th><th>Confidence</th></tr></thead>
                    <tbody>
                        ${Object.entries(verdict.details || {}).map(([param, d]) => `
                            <tr>
                                <td>${param}</td>
                                <td>${d.mean.toFixed(2)} ${d.unit}</td>
                                <td>${d.limit ? d.limit + ' ' + d.unit : 'N/A'}</td>
                                <td class="${d.status === 'exceeds_limit' ? 'exceed' : 'within'}">${d.status}</td>
                                <td>${(d.confidence * 100).toFixed(0)}%</td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            </div>
        `;
    }
    
    _renderContaminantsTab(contaminants, verdict = null) {
        const allParams = this._getOrderedAllParameters(verdict?.details, contaminants?.parameters);
        if (!allParams.length) {
            return '<div class="tab-panel" id="tab-contaminants"><p class="placeholder">No water parameter measurements available for this station.</p></div>';
        }
        const exceedingCount = allParams.filter(p => p.status === 'exceeds_limit').length;
        const safeCount = allParams.length - exceedingCount;
        const worstList = contaminants?.worst_contaminants || [];

        return `
            <div class="tab-panel" id="tab-contaminants">
                <div class="summary-cards">
                    <div class="summary-card"><strong>${allParams.length}</strong> Checked</div>
                    <div class="summary-card"><strong>${exceedingCount}</strong> Exceeding</div>
                    <div class="summary-card"><strong>${safeCount}</strong> Within Limit</div>
                    <div class="summary-card"><strong>${worstList.slice(0, 3).join(', ') || 'None'}</strong> Worst</div>
                </div>
                <div class="key-finding" style="font-size:0.82em;margin-bottom:8px;">
                    <strong>Judgment Standards Used:</strong> Drinking (BIS IS 10500 / WHO), Bathing (CPCB Class B), Irrigation &amp; Fishing thresholds.
                </div>
                <div class="treatment-controls">
                    <select class="form-select" onchange="window.ui.filterStationParametersTable(this.value)">
                        <option value="all">All Judged Parameters (${allParams.length})</option>
                        <option value="exceeding">Exceeding Limits Only (${exceedingCount})</option>
                        <option value="safe">Within Safe Limit Only (${safeCount})</option>
                    </select>
                </div>
                <div class="table-container">
                    <table class="data-table" id="station-params-table">
                        <thead><tr><th>Parameter</th><th>Mean</th><th>Min &ndash; Max</th><th>Drinking</th><th>Bathing</th><th>Irrigation</th><th>Fishing</th><th>Exceed</th><th>Trend</th><th>Status</th></tr></thead>
                        <tbody>
                            ${this._buildAllParameterRows(allParams, 'all')}
                        </tbody>
                    </table>
                </div>
            </div>
        `;
    }
    
    _renderGeochemTab(geochem) {
        if (!geochem || geochem.error) return '<div class="tab-panel" id="tab-geochem"><p class="placeholder">No geochemical data available</p></div>';
        const sampleSpec = geochem.speciation?.[0] || {};
        const phVal = geochem.ph ?? sampleSpec.ph ?? 7.5;
        const peVal = geochem.pe ?? sampleSpec.pe ?? 4.0;
        const tempVal = geochem.temperature ?? sampleSpec.temperature ?? 25.0;
        
        return `
            <div class="tab-panel" id="tab-geochem">
                <div class="geochem-header">
                    <p><strong>Method:</strong> ${geochem.method || 'PyEQL / Analytical'} | <strong>pH:</strong> ${phVal.toFixed(1)} | <strong>pe:</strong> ${peVal.toFixed(1)} | <strong>Temp:</strong> ${tempVal.toFixed(1)}°C</p>
                    <span class="confidence confidence-${geochem.confidence}">Confidence: ${geochem.confidence}</span>
                </div>
                
                <h4>Speciation</h4>
                <table class="data-table"><thead><tr><th>Element</th><th>Dominant Species</th><th>Distribution</th></tr></thead><tbody>
                    ${geochem.speciation?.map(s => `
                        <tr>
                            <td>${s.parameter}</td>
                            <td><strong>${s.dominant_species}</strong></td>
                            <td>${Object.entries(s.species).map(([sp, frac]) => `${sp}: ${(frac*100).toFixed(1)}%`).join(', ')}</td>
                        </tr>
                    `).join('')}
                </tbody></table>
                
                <h4>Saturation Indices</h4>
                <table class="data-table"><thead><tr><th>Mineral</th><th>SI</th><th>Status</th></tr></thead><tbody>
                    ${geochem.saturation_indices?.map(si => `
                        <tr>
                            <td>${si.mineral}</td>
                            <td>${si.saturation_index.toFixed(2)}</td>
                            <td class="${si.status === 'oversaturated' ? 'exceed' : si.status === 'undersaturated' ? 'within' : ''}">${si.status}</td>
                        </tr>
                    `).join('')}
                </tbody></table>
                
                <h4>Key Findings</h4>
                ${geochem.key_findings?.map(f => `<div class="key-finding">${f}</div>`).join('') || '<p>No findings</p>'}
                
                <div class="geochem-effects">
                    <h4>pH Effect</h4><p>${geochem.ph_effect}</p>
                    <h4>Redox Effect</h4><p>${geochem.redox_effect}</p>
                </div>
            </div>
        `;
    }
    
    _renderForecastTab(forecast) {
        if (forecast === null) return '<div class="tab-panel" id="tab-forecast"><div class="loading-placeholder">Computing 12-month SARIMA + XGBoost forecast...</div></div>';
        if (!forecast?.length) return '<div class="tab-panel" id="tab-forecast"><p class="placeholder">No forecast data available</p></div>';
        
        return `
            <div class="tab-panel" id="tab-forecast">
                <div class="forecast-controls">
                    <select id="forecast-param" class="form-select" onchange="window.ui.updateForecastChart(this.value)">
                        ${forecast.map(f => `<option value="${f.parameter}">${f.parameter} (${f.unit})</option>`).join('')}
                    </select>
                    <select id="forecast-model" class="form-select"><option value="ensemble">Ensemble</option><option value="sarima">SARIMA</option><option value="xgboost">XGBoost</option></select>
                    <input type="number" id="forecast-horizon" value="12" min="1" max="24" class="form-input" style="width:80px" placeholder="Months">
                    <button class="btn btn-primary" onclick="window.ui.generateForecast()">Generate</button>
                </div>
                <div id="forecast-content"></div>
                <div id="forecast-chart" class="chart-container"></div>
            </div>
        `;
    }
    
    _renderHealthTab(health) {
        if (!health || !health.hazard_quotients?.length) {
            return '<div class="tab-panel" id="tab-health"><p class="placeholder">No health risk data</p></div>';
        }
        
        return `
            <div class="tab-panel" id="tab-health">
                <div class="health-summary">
                    <div class="summary-card ${health.overall_risk_adult === 'high' || health.overall_risk_adult === 'moderate' ? 'risk' : ''}">
                        <strong>Adult Risk: ${health.overall_risk_adult.toUpperCase()}</strong><br>
                        Hazard Index: ${health.cumulative_hq_adult.toFixed(3)}
                    </div>
                    <div class="summary-card ${health.overall_risk_child === 'high' || health.overall_risk_child === 'moderate' ? 'risk' : ''}">
                        <strong>Child Risk: ${health.overall_risk_child.toUpperCase()}</strong><br>
                        Hazard Index: ${health.cumulative_hq_child.toFixed(3)}
                    </div>
                </div>
                <table class="data-table">
                    <thead><tr><th>Parameter</th><th>Conc.</th><th>HQ Adult</th><th>HQ Child</th><th>Risk Adult</th><th>Risk Child</th><th>Carcinogenic</th></tr></thead>
                    <tbody>
                        ${health.hazard_quotients.map(hq => `
                            <tr>
                                <td>${hq.parameter}</td>
                                <td>${hq.concentration.toFixed(3)}</td>
                                <td>${hq.hq_adult.toFixed(3)}</td>
                                <td>${hq.hq_child.toFixed(3)}</td>
                                <td class="risk-${hq.risk_level_adult}">${hq.risk_level_adult}</td>
                                <td class="risk-${hq.risk_level_child}">${hq.risk_level_child}</td>
                                <td>${hq.is_carcinogenic ? 'Yes' : 'No'}</td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
                ${health.priority_contaminants.length ? `<p><strong>Priority:</strong> ${health.priority_contaminants.join(', ')}</p>` : ''}
            </div>
        `;
    }
    
    _renderBloomTab(bloom) {
        if (!bloom) return '<div class="tab-panel" id="tab-bloom"><p class="placeholder">No bloom data</p></div>';
        
        return `
            <div class="tab-panel" id="tab-bloom">
                <div class="risk-gauge" id="bloom-gauge"></div>
                <p><strong>Risk:</strong> <span class="risk-${bloom.risk_level}">${bloom.risk_level.toUpperCase()}</span> (${(bloom.probability * 100).toFixed(0)}%)</p>
                <p><strong>Forecast:</strong> ${bloom.forecast_days} days</p>
                <h4>Key Factors</h4>
                <ul>${Object.entries(bloom.factors).map(([k,v]) => `<li>${k}: ${v}</li>`).join('')}</ul>
            </div>
        `;
    }
    
    _renderTreatmentTab(treatment, waterbodyId) {
        const contaminants = ['fluoride', 'arsenate', 'arsenite', 'nitrate', 'lead', 'cadmium'];
        return `
            <div class="tab-panel" id="tab-treatment">
                <div class="treatment-controls">
                    <select id="treatment-contaminant" class="form-select">
                        ${contaminants.map(c => `<option value="${c}" ${treatment?.target_contaminant === c ? 'selected' : ''}>${c}</option>`).join('')}
                    </select>
                    <input type="number" id="treatment-volume" class="form-input" value="1000" min="100" step="500" style="width:110px" title="Volume (Liters)">
                    <button class="btn btn-primary" onclick="window.ui.runTreatmentDesign('${waterbodyId}')">Design Treatment</button>
                </div>
                <div id="treatment-details">
                    ${this._renderTreatmentBody(treatment)}
                </div>
                <div id="treatment-binding-chart" class="chart-container"></div>
                <div id="treatment-cost-chart" class="chart-container"></div>
            </div>
        `;
    }

    _renderTreatmentBody(treatment) {
        if (!treatment) return '<p class="placeholder">Select a contaminant and click Design Treatment.</p>';
        return `
            <div class="treatment-card treatment-recommended">
                <h4>✅ Recommended: ${treatment.recommended} (${treatment.target_contaminant})</h4>
                <p>Initial: <strong>${treatment.initial_concentration.toFixed(3)} mg/L</strong> → Target: <strong>${treatment.target_concentration.toFixed(3)} mg/L</strong></p>
                <p>Dose: <strong>${treatment.dose_mg_per_L} mg/L</strong> | Est. Cost: <strong>₹${treatment.cost_per_1000L.toFixed(2)} / 1000L</strong></p>
                <span class="confidence confidence-${treatment.confidence}">Confidence: ${treatment.confidence}</span>
            </div>
            <table class="data-table">
                <thead><tr><th>Adsorbent</th><th>ΔE (kJ/mol)</th><th>qmax (mg/g)</th><th>Dose (mg/L)</th><th>Cost/1000L (₹)</th></tr></thead>
                <tbody>
                    ${(treatment.ranked_adsorbents || []).map(a => `
                        <tr class="${a.adsorbent === treatment.recommended ? 'treatment-recommended' : ''}">
                            <td><strong>${a.adsorbent}</strong></td>
                            <td>${a.binding_energy_kjmol.toFixed(1)}</td>
                            <td>${a.qmax_mg_g}</td>
                            <td>${a.dose_mg_per_L}</td>
                            <td>₹${a.cost_per_1000L_INR.toFixed(2)}</td>
                        </tr>
                    `).join('')}
                </tbody>
            </table>
        `;
    }

    _renderAnomaliesTab(anomalies, sources) {
        const hasAnom = anomalies && anomalies.anomalies?.length;
        const hasSources = sources && (sources.comparisons?.length || sources.suspected_entry_points?.length);
        if (!hasAnom && !hasSources) {
            return '<div class="tab-panel" id="tab-anomalies"><p class="success">No anomalies or elevated pollution sources detected</p></div>';
        }
        
        return `
            <div class="tab-panel" id="tab-anomalies">
                ${hasAnom ? `
                    <div class="summary-cards">
                        <div class="summary-card"><strong>${anomalies.total_anomalies}</strong> Total</div>
                        <div class="summary-card"><strong>${(anomalies.anomaly_rate * 100).toFixed(1)}%</strong> Rate</div>
                        <div class="summary-card"><strong>${anomalies.recent_anomalies.length}</strong> Recent</div>
                    </div>
                    ${anomalies.recent_anomalies.length ? `
                        <h4>Recent Anomalies</h4>
                        <table class="data-table">
                            <thead><tr><th>Date</th><th>Parameter</th><th>Value</th><th>Expected</th><th>Method</th><th>Severity</th></tr></thead>
                            <tbody>
                                ${anomalies.recent_anomalies.slice(0,10).map(a => `
                                    <tr>
                                        <td>${new Date(a.timestamp).toLocaleDateString()}</td>
                                        <td>${a.parameter}</td>
                                        <td>${a.value.toFixed(3)}</td>
                                        <td>${a.expected_range[0].toFixed(2)} - ${a.expected_range[1].toFixed(2)}</td>
                                        <td>${a.method}</td>
                                        <td><span class="severity-${a.severity}">${a.severity}</span></td>
                                    </tr>
                                `).join('')}
                            </tbody>
                        </table>
                    ` : ''}
                ` : '<p class="success">No recent anomalies detected</p>'}
                ${hasSources ? `
                    <h4>Probable Pollution Sources</h4>
                    ${sources.suspected_entry_points?.length ? `
                        <ul>${sources.suspected_entry_points.map(s => `
                            <li><strong>${s.parameter}</strong> (${s.mean_concentration} vs limit ${s.limit}): ${s.probable_sources.join(', ')}</li>
                        `).join('')}</ul>
                    ` : '<p>No parameters exceed basin baseline.</p>'}
                ` : ''}
            </div>
        `;
    }

    _renderWhatIfTab(scenarios, waterbodyId) {
        const list = scenarios || window.AQUATWIN_CONFIG?.WHATIF_SCENARIOS || [];
        return `
            <div class="tab-panel" id="tab-whatif">
                <div class="whatif-controls">
                    <select id="whatif-scenario" class="form-select">
                        ${list.map(s => `<option value="${s.id}">${s.name}</option>`).join('')}
                    </select>
                    <button class="btn btn-primary" onclick="window.ui.runWhatIf('${waterbodyId}')">Simulate Scenario</button>
                </div>
                <div id="whatif-result">
                    <p class="placeholder">Select an intervention scenario to see illustrative projected WQI and verdict.</p>
                </div>
            </div>
        `;
    }

    _renderRankingTab(ranking) {
        if (!ranking || !ranking.rankings?.length) {
            return '<div class="tab-panel" id="tab-ranking"><p class="placeholder">No ranking data available</p></div>';
        }
        return `
            <div class="tab-panel" id="tab-ranking">
                <h4>WQI Ranking — ${ranking.region}</h4>
                <div id="wqi-ranking-chart" class="chart-container"></div>
                <table class="data-table">
                    <thead><tr><th>Rank</th><th>Waterbody</th><th>WQI</th><th>Category</th></tr></thead>
                    <tbody>
                        ${ranking.rankings.map((r, idx) => `
                            <tr>
                                <td>#${idx + 1}</td>
                                <td>${r.waterbody_id}</td>
                                <td>${r.wqi}</td>
                                <td>${r.category}</td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            </div>
        `;
    }
    
    _renderReportTab(waterbodyId) {
        return `
            <div class="tab-panel" id="tab-report">
                <div class="report-controls">
                    <label class="checkbox-label"><input type="checkbox" id="rpt-forecast" checked> Forecast</label>
                    <label class="checkbox-label"><input type="checkbox" id="rpt-treatment" checked> Treatment</label>
                    <label class="checkbox-label"><input type="checkbox" id="rpt-health" checked> Health Risk</label>
                    <label class="checkbox-label"><input type="checkbox" id="rpt-geochem" checked> Geochemistry</label>
                    <label class="checkbox-label"><input type="checkbox" id="rpt-anomalies" checked> Anomalies</label>
                    <label class="checkbox-label"><input type="checkbox" id="rpt-bloom" checked> Bloom Risk</label>
                    <label class="checkbox-label"><input type="checkbox" id="rpt-whatif" checked> What-If</label>
                </div>
                <div class="sheet-actions">
                    <button class="btn btn-primary" onclick="window.ui.generateReport('${waterbodyId}')">📄 Generate PDF Report</button>
                    <button class="btn btn-secondary" onclick="window.ui.openHtmlPreview('${waterbodyId}')">👁️ Preview HTML</button>
                    <button class="btn btn-secondary" id="download-report-btn" style="display:none;">⬇️ Download PDF</button>
                </div>
                <div id="report-status"></div>
            </div>
        `;
    }
    
    // ==================== Chart & Interactive Updates ====================
    
    updateForecastChart(parameter) {
        const existing = this._latestDetailsData?.forecast?.find(f => f.parameter === parameter);
        if (existing) {
            this._renderForecastPayload(existing);
        } else {
            this.generateForecast();
        }
    }

    _renderForecastPayload(result) {
        if (!result) return;
        window.aquaTwinCharts?.createTimeSeriesChart('forecast-chart', {
            forecast: {
                timestamps: result.points.map(p => p.timestamp),
                values: result.points.map(p => p.value),
                lower_95: result.points.map(p => p.lower_95),
                upper_95: result.points.map(p => p.upper_95),
                lower_80: result.points.map(p => p.lower_80),
                upper_80: result.points.map(p => p.upper_80),
            }
        }, { title: `${result.parameter} Forecast`, yTitle: result.unit });

        const contentEl = document.getElementById('forecast-content');
        if (contentEl) {
            contentEl.innerHTML = `
                <div class="forecast-header">
                    <h4>${result.parameter} (${result.unit || 'index'}) - ${result.model_used}</h4>
                    <span class="confidence confidence-${result.confidence}">Confidence: ${result.confidence}</span>
                </div>
                ${result.warning ? `<div class="warning">${result.warning}</div>` : ''}
                ${result.backtest_mae != null ? `<p class="validation-metrics">Backtest MAE: ${result.backtest_mae.toFixed(3)}, RMSE: ${result.backtest_rmse.toFixed(3)}</p>` : ''}
            `;
        }
    }
    
    async generateForecast() {
        const param = document.getElementById('forecast-param')?.value;
        const model = document.getElementById('forecast-model')?.value;
        const horizon = parseInt(document.getElementById('forecast-horizon')?.value) || 12;
        
        if (!param || !this.currentWaterbody) return;
        
        this.showLoading('Generating forecast...');
        
        try {
            const result = await window.aquaTwinAPI.getParameterForecast(
                this.currentWaterbody.id,
                param,
                { horizon_months: horizon, model, backtest: true }
            );
            this.hideLoading();
            this._renderForecastPayload(result);
        } catch (err) {
            this.hideLoading();
            this.showToast('Forecast failed: ' + err.message, 'error');
        }
    }

    async runTreatmentDesign(waterbodyId) {
        const contaminant = document.getElementById('treatment-contaminant')?.value || 'fluoride';
        const volume = parseFloat(document.getElementById('treatment-volume')?.value) || 1000;
        this.showLoading('Designing treatment...');
        try {
            const [design, cost] = await Promise.all([
                window.aquaTwinAPI.designTreatment(waterbodyId, contaminant),
                window.aquaTwinAPI.estimateCost(waterbodyId, contaminant, volume),
            ]);
            this.hideLoading();
            const detailsEl = document.getElementById('treatment-details');
            if (detailsEl) {
                detailsEl.innerHTML = this._renderTreatmentBody(design) + `
                    <div class="key-finding">
                        For <strong>${volume.toLocaleString()} L</strong>: total adsorbent <strong>${cost.total_adsorbent_kg} kg</strong>,
                        estimated cost <strong>₹${cost.estimated_cost_INR}</strong>.
                    </div>
                `;
            }
            window.aquaTwinCharts?.createAdsorbentChart('treatment-binding-chart', design.ranked_adsorbents, {
                recommended: design.recommended,
            });
            window.aquaTwinCharts?.createCostChart('treatment-cost-chart', design.ranked_adsorbents, {
                recommended: design.recommended,
            });
        } catch (err) {
            this.hideLoading();
            this.showToast('Treatment design failed: ' + err.message, 'error');
        }
    }

    async runWhatIf(waterbodyId) {
        const scenarioId = document.getElementById('whatif-scenario')?.value;
        if (!scenarioId) return;
        this.showLoading('Running what-if simulation...');
        try {
            const res = await window.aquaTwinAPI.runWhatIfScenario(waterbodyId, scenarioId);
            this.hideLoading();
            const el = document.getElementById('whatif-result');
            if (el) {
                el.innerHTML = `
                    <div class="treatment-card">
                        <h4>${res.name}</h4>
                        <p>${res.description}</p>
                        <p><strong>Projected WQI:</strong> ${res.projected_wqi ?? 'N/A'} | <strong>Projected Verdict:</strong> ${(res.projected_verdict || 'N/A').toUpperCase()}</p>
                        <p style="font-size:0.85em;color:#666;">${res.note}</p>
                    </div>
                `;
            }
        } catch (err) {
            this.hideLoading();
            this.showToast('What-If simulation failed: ' + err.message, 'error');
        }
    }

    openHtmlPreview(waterbodyId) {
        window.open(`${window.aquaTwinAPI.baseUrl}/reports/${waterbodyId}/preview?format=html`, '_blank');
    }
    
    async generateReport(waterbodyId) {
        const options = {
            include_forecast: document.getElementById('rpt-forecast')?.checked ?? true,
            include_treatment: document.getElementById('rpt-treatment')?.checked ?? true,
            include_health: document.getElementById('rpt-health')?.checked ?? true,
            include_geochem: document.getElementById('rpt-geochem')?.checked ?? true,
            include_anomalies: document.getElementById('rpt-anomalies')?.checked ?? true,
            include_bloom: document.getElementById('rpt-bloom')?.checked ?? true,
            include_whatif: document.getElementById('rpt-whatif')?.checked ?? true,
            format: 'pdf',
        };
        
        this.showLoading('Generating PDF report...');
        
        try {
            const result = await window.aquaTwinAPI.generateReport({ ...options, waterbody_id: waterbodyId });
            
            let attempts = 0;
            const pollInterval = setInterval(async () => {
                attempts += 1;
                try {
                    const status = await fetch(`${window.aquaTwinAPI.baseUrl}/reports/status/${result.report_id}`);
                    if (status.ok) {
                        clearInterval(pollInterval);
                        this.hideLoading();
                        const dlBtn = document.getElementById('download-report-btn');
                        if (dlBtn) {
                            dlBtn.style.display = 'inline-block';
                            dlBtn.onclick = () => this.downloadReport(result.report_id);
                        }
                        const statusEl = document.getElementById('report-status');
                        if (statusEl) statusEl.innerHTML = '<p class="within">Report ready! Downloading...</p>';
                        this.showToast('Report ready!', 'success');
                        this.downloadReport(result.report_id);
                    } else if (attempts >= 20) {
                        clearInterval(pollInterval);
                        this.hideLoading();
                        this.showToast('Report generation timed out', 'error');
                    }
                } catch (e) {
                    if (attempts >= 20) {
                        clearInterval(pollInterval);
                        this.hideLoading();
                    }
                }
            }, 1500);
            
        } catch (err) {
            this.hideLoading();
            this.showToast('Report generation failed: ' + err.message, 'error');
        }
    }
    
    downloadReport(reportId) {
        window.aquaTwinAPI.downloadReport(reportId)
            .then(blob => {
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `aquatwin_report_${reportId}.pdf`;
                a.click();
                URL.revokeObjectURL(url);
            })
            .catch(err => this.showToast('Download failed: ' + err.message, 'error'));
    }
    
    shareWaterbody(waterbodyId) {
        const url = `${window.location.origin}${window.location.pathname}?wb=${waterbodyId}`;
        if (navigator.share) {
            navigator.share({ title: 'AquaTwin Waterbody', url }).catch(() => {});
        } else if (navigator.clipboard) {
            navigator.clipboard.writeText(url);
            this.showToast('Link copied to clipboard!', 'success');
        }
    }
    
    // ==================== Utility ====================
    
    _debounce(fn, delay) {
        let timeoutId;
        return (...args) => {
            clearTimeout(timeoutId);
            timeoutId = setTimeout(() => fn.apply(this, args), delay);
        };
    }
    
    _restoreState() {
        const savedState = localStorage.getItem('aquatwin_sheet_state');
        if (savedState) {
            this.sheetState = savedState;
        }
    }
}

// Export (initialized by app.js)
window.AquaTwinUI = AquaTwinUI;