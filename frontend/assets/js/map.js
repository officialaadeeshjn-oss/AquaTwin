/**
 * AquaTwin v2 Map Module
 * Handles Leaflet map, markers, layers, and interactions
 */
class AquaTwinMap {
    constructor(options = {}) {
        this.options = {
            container: 'map',
            center: window.AQUATWIN_CONFIG?.MAP?.DEFAULT_CENTER || [12.97, 77.59],
            zoom: window.AQUATWIN_CONFIG?.MAP?.DEFAULT_ZOOM || 10,
            ...options,
        };
        
        this.map = null;
        this.layers = {
            street: null,
            satellite: null,
            wqi: null,
            anomalies: null,
        };
        this.currentLayer = 'street';
        this.markers = L.layerGroup();
        this.pinDiscoveryLayer = L.layerGroup();
        this.selectedMarker = null;
        this.pinMarker = null;
        this.drawControl = null;
        this.drawnItems = L.featureGroup();
        this.debounceTimer = null;
        
        // Cluster group for markers (fallback to LayerGroup if plugin unavailable)
        this.clusterGroup = typeof L.markerClusterGroup === 'function'
            ? L.markerClusterGroup({
                maxClusterRadius: window.AQUATWIN_CONFIG?.CLUSTER?.RADIUS || 80,
                spiderfyOnMaxZoom: window.AQUATWIN_CONFIG?.CLUSTER?.SPIDERFY_ON_MAX_ZOOM || true,
                showCoverageOnHover: window.AQUATWIN_CONFIG?.CLUSTER?.SHOW_COVERAGE_ON_HOVER || true,
                iconCreateFunction: this._createClusterIcon.bind(this),
            })
            : L.layerGroup();
        
        this._initMap();
        this._setupEventListeners();
    }
    
    _initMap() {
        // Create map
        this.map = L.map(this.options.container, {
            center: this.options.center,
            zoom: this.options.zoom,
            minZoom: this.options.minZoom || 3,
            maxZoom: this.options.maxZoom || 19,
            zoomControl: false,
            attributionControl: false,
            tap: true,
        });
        
        // Add tile layers
        this._addTileLayers();
        
        // Add cluster group and pin discovery layer
        this.map.addLayer(this.clusterGroup);
        this.map.addLayer(this.pinDiscoveryLayer);
        
        // Add drawn items
        this.map.addLayer(this.drawnItems);
        
        // Add custom controls
        this._addCustomControls();
        
        // Store initial view in URL
        this._updateURL();
        
        // Map events
        this.map.on('moveend', () => this._updateURL());
        this.map.on('zoomend', () => this._updateZoomDisplay());
        this.map.on('click', (e) => this._onMapClick(e));
        this.map.on('movestart', () => this._hidePopups());
        
        // Coordinate display
        this.map.on('mousemove', (e) => this._updateCoordinates(e));
        
        // Touch support for mobile
        this.map.on('tap', (e) => this._onMapTap(e));

        // Ensure Leaflet calculates full container dimensions after layout settles
        setTimeout(() => this.map?.invalidateSize(), 150);
    }
    
    _addTileLayers() {
        const config = window.AQUATWIN_CONFIG?.MAP || {};
        
        // Street layer (OpenStreetMap)
        this.layers.street = L.tileLayer(config.TILE_URL || 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: config.TILE_ATTRIBUTION || '© OpenStreetMap contributors',
            maxZoom: 19,
        });
        
        // Satellite layer
        this.layers.satellite = L.tileLayer(config.SATELLITE_TILE_URL || 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
            attribution: config.SATELLITE_ATTRIBUTION || 'Tiles © Esri',
            maxZoom: 19,
        });
        
        // Add default layer
        this.map.addLayer(this.layers.street);
    }
    
    _addCustomControls() {
        // Zoom control (custom position)
        L.control.zoom({ position: 'bottomright' }).addTo(this.map);
        
        // Scale control
        L.control.scale({ position: 'bottomleft', metric: true, imperial: false }).addTo(this.map);
        
        // Custom attribution
        if (!this.map.attributionControl) {
            this.map.attributionControl = L.control.attribution({ position: 'bottomright', prefix: '' }).addTo(this.map);
        } else {
            this.map.attributionControl.setPrefix('');
        }
        this.map.attributionControl.addAttribution('© OpenStreetMap contributors | AquaTwin');
    }
    
    _createClusterIcon(cluster) {
        const count = cluster.getChildCount();
        let size = 40;
        let className = 'marker-cluster';
        
        if (count < 10) {
            size = 40;
            className += ' cluster-small';
        } else if (count < 100) {
            size = 50;
            className += ' cluster-medium';
        } else {
            size = 60;
            className += ' cluster-large';
        }
        
        return L.divIcon({
            html: `<div><span>${count}</span></div>`,
            className: className,
            iconSize: L.point(size, size),
            iconAnchor: L.point(size / 2, size / 2),
        });
    }
    
    _setupEventListeners() {
        // Layer toggle buttons will be handled by UI module
        window.addEventListener('layerChange', (e) => this.setLayer(e.detail.layer));
        
        // Listen for waterbody selection
        window.addEventListener('waterbodySelect', (e) => {
            if (e.detail?.waterbody) {
                this.selectWaterbody(e.detail.waterbody);
            }
        });
        
        // Listen for pin placement
        window.addEventListener('placePin', (e) => this.placePin(e.detail.lat, e.detail.lng));
        
        // Listen for clear pin
        window.addEventListener('clearPin', () => this.clearPin());
    }
    
    // ==================== Layer Management ====================
    
    setLayer(layerName) {
        if (this.layers[layerName]) {
            // Remove current layer
            this.map.eachLayer((layer) => {
                if (layer instanceof L.TileLayer && layer !== this.layers[layerName]) {
                    this.map.removeLayer(layer);
                }
            });
            
            // Add new layer
            this.map.addLayer(this.layers[layerName]);
            this.currentLayer = layerName;
            
            // Update legend
            this._updateLegend(layerName);
        }
    }
    
    _updateLegend(layerName) {
        const legend = document.getElementById('map-legend');
        if (!legend) return;
        
        const legends = {
            street: `
                <div class="legend-title">Base Map</div>
                <div class="legend-item"><span class="legend-color" style="background:#3498db"></span> Streets</div>
            `,
            satellite: `
                <div class="legend-title">Base Map</div>
                <div class="legend-item"><span class="legend-color" style="background:#2c3e50"></span> Satellite</div>
            `,
            wqi: `
                <div class="legend-title">Water Quality Index</div>
                <div class="legend-item"><span class="legend-color" style="background:#27ae60"></span> Excellent (0-25)</div>
                <div class="legend-item"><span class="legend-color" style="background:#2ecc71"></span> Good (25-50)</div>
                <div class="legend-item"><span class="legend-color" style="background:#f39c12"></span> Poor (50-75)</div>
                <div class="legend-item"><span class="legend-color" style="background:#e67e22"></span> Very Poor (75-100)</div>
                <div class="legend-item"><span class="legend-color" style="background:#c0392b"></span> Unsuitable (>100)</div>
            `,
            anomalies: `
                <div class="legend-title">Anomaly Alerts</div>
                <div class="legend-item"><span class="legend-color" style="background:#dc3545"></span> High Severity</div>
                <div class="legend-item"><span class="legend-color" style="background:#fd7e14"></span> Medium Severity</div>
                <div class="legend-item"><span class="legend-color" style="background:#f39c12"></span> Low Severity</div>
            `,
        };
        
        legend.innerHTML = legends[layerName] || legends.street;
    }
    
    // ==================== Marker Management ====================
    
    addWaterbodies(waterbodies) {
        this.clusterGroup.clearLayers();
        
        waterbodies.forEach(wb => {
            const marker = this._createWaterbodyMarker(wb);
            this.clusterGroup.addLayer(marker);
        });
        
        // Fit bounds if we have waterbodies
        if (waterbodies.length > 0) {
            const bounds = L.latLngBounds(waterbodies.map(wb => [wb.latitude, wb.longitude]));
            this.map.fitBounds(bounds.pad(0.1));
        }
        setTimeout(() => this.map?.invalidateSize(), 100);
    }
    
    _createWaterbodyMarker(waterbody) {
        const config = window.AQUATWIN_CONFIG?.WATER_BODY_TYPE?.[waterbody.water_body_type] || {};
        const verdictColor = waterbody.verdict ? window.AQUATWIN_CONFIG?.VERDICT?.[waterbody.verdict]?.color : config.color;
        
        const marker = L.circleMarker([waterbody.latitude, waterbody.longitude], {
            radius: 10,
            fillColor: verdictColor || config.color || '#3498db',
            color: '#fff',
            weight: 2,
            opacity: 1,
            fillOpacity: 0.9,
        });
        
        // Store waterbody data
        marker.waterbody = waterbody;
        
        // Popup content
        const popupContent = this._createPopupContent(waterbody);
        marker.bindPopup(popupContent, {
            maxWidth: 300,
            className: 'waterbody-popup',
        });
        
        // Click event
        marker.on('click', (e) => {
            if (e?.originalEvent) L.DomEvent.stopPropagation(e.originalEvent);
            this.selectWaterbody(waterbody);
            this._updateURL({ wb: waterbody.id });
        });
        
        // Hover preview
        marker.on('mouseover', (e) => {
            this._showHoverPreview(waterbody, e.latlng);
        });
        
        marker.on('mouseout', () => {
            this._hideHoverPreview();
        });
        
        return marker;
    }
    
    _createPopupContent(waterbody) {
        const verdict = waterbody.verdict;
        const verdictConfig = window.AQUATWIN_CONFIG?.VERDICT?.[verdict] || {};
        const typeConfig = window.AQUATWIN_CONFIG?.WATER_BODY_TYPE?.[waterbody.water_body_type] || {};
        
        let html = `
            <div class="popup-content">
                <div class="popup-header">
                    <h3>${waterbody.name}</h3>
                    <span class="verdict-badge verdict-${verdict}">${verdictConfig.icon || ''} ${verdictConfig.label || verdict}</span>
                </div>
                <div class="popup-meta">
                    <div class="meta-item"><strong>Type:</strong> ${typeConfig.label || waterbody.water_body_type}</div>
                    <div class="meta-item"><strong>District:</strong> ${waterbody.district}, ${waterbody.state}</div>
                    <div class="meta-item"><strong>Basin:</strong> ${waterbody.basin || 'N/A'}</div>
                    ${waterbody.wqi !== null ? `<div class="meta-item"><strong>WQI:</strong> ${waterbody.wqi} (${waterbody.wqi_category || 'N/A'})</div>` : ''}
                </div>
                <div class="popup-actions">
                    <button class="btn btn-primary btn-sm" onclick="window.dispatchEvent(new CustomEvent('waterbodySelect', {detail:{waterbodyId:'${waterbody.id}'}}))">View Details</button>
                </div>
            </div>
        `;
        return html;
    }
    
    selectWaterbody(waterbody) {
        this.selectedMarker = waterbody;
        if (waterbody?.latitude != null && waterbody?.longitude != null) {
            this.map.setView([waterbody.latitude, waterbody.longitude], Math.max(this.map.getZoom(), 12));
        }
        
        // Emit event for UI update
        window.dispatchEvent(new CustomEvent('waterbodySelected', { detail: { waterbody } }));
        
        // Open popup if marker exists
        this.clusterGroup.eachLayer((layer) => {
            if (layer.waterbody && layer.waterbody.id === waterbody.id) {
                layer.openPopup();
            }
        });
    }
    
    // ==================== Pin Management ====================
    
    placePin(lat, lng) {
        if (this.pinMarker) {
            this.map.removeLayer(this.pinMarker);
        }
        
        this.pinMarker = L.marker([lat, lng], {
            icon: L.divIcon({
                className: 'pin-marker',
                html: `
                    <div class="pin-icon">
                        <svg width="32" height="48" viewBox="0 0 24 48" fill="none" stroke="#e74c3c" stroke-width="2">
                            <path d="M12 2C12 2 12 24 12 24S12 2 12 2Z"></path>
                            <circle cx="12" cy="14" r="4" fill="#e74c3c"></circle>
                        </svg>
                    </div>
                `,
                iconSize: [32, 48],
                iconAnchor: [16, 48],
            }),
            draggable: true,
            zIndexOffset: 1000,
        }).addTo(this.map);
        
        this.pinMarker.on('dragend', (e) => {
            const pos = e.target.getLatLng();
            window.dispatchEvent(new CustomEvent('pinMoved', { detail: { lat: pos.lat, lng: pos.lng } }));
            this._updateURL({ lat: pos.lat, lng: pos.lng });
        });
        
        // Show pin info
        this._showPinInfo(lat, lng);
        this._updateURL({ lat, lng });
        window.dispatchEvent(new CustomEvent('pinDropped', { detail: { lat, lng } }));
        
        return this.pinMarker;
    }
    
    clearPin() {
        if (this.pinMarker) {
            this.map.removeLayer(this.pinMarker);
            this.pinMarker = null;
            this.pinDiscoveryLayer.clearLayers();
            window.dispatchEvent(new CustomEvent('pinCleared'));
        }
    }

    showPinDiscoveries(waterbodies = [], borewells = []) {
        this.pinDiscoveryLayer.clearLayers();
        waterbodies.forEach(wb => {
            if (wb.latitude == null || wb.longitude == null) return;
            const m = L.circleMarker([wb.latitude, wb.longitude], {
                radius: 6,
                fillColor: '#17a2b8',
                color: '#ffffff',
                weight: 1.5,
                fillOpacity: 0.85,
            }).bindPopup(`<strong>${wb.name}</strong><br>${wb.water_body_type} · ${wb.distance_km} km<br><small>${wb.source}</small>`);
            m.on('click', (ev) => { if (ev?.originalEvent) L.DomEvent.stopPropagation(ev.originalEvent); });
            this.pinDiscoveryLayer.addLayer(m);
        });
        borewells.forEach(bw => {
            if (bw.latitude == null || bw.longitude == null) return;
            const m = L.circleMarker([bw.latitude, bw.longitude], {
                radius: 6,
                fillColor: '#8e44ad',
                color: '#ffffff',
                weight: 1.5,
                fillOpacity: 0.85,
            }).bindPopup(`<strong>🚰 ${bw.name}</strong><br>Borewell · ${bw.distance_km} km<br><small>${bw.source}</small>`);
            m.on('click', (ev) => { if (ev?.originalEvent) L.DomEvent.stopPropagation(ev.originalEvent); });
            this.pinDiscoveryLayer.addLayer(m);
        });
    }
    
    _showPinInfo(lat, lng) {
        const content = `
            <div class="pin-info">
                <h4>📍 Dropped Pin</h4>
                <p>${lat.toFixed(5)}, ${lng.toFixed(5)}</p>
                <div style="display:flex;gap:6px;flex-wrap:wrap;">
                    <button class="btn btn-primary btn-sm" onclick="window.ui?.showPinReport(${lat}, ${lng})">5-Yr Pin Report</button>
                    <button class="btn btn-secondary btn-sm" onclick="window.aquaTwinMap.clearPin()">Clear Pin</button>
                </div>
            </div>
        `;
        
        if (this.pinMarker) {
            this.pinMarker.bindPopup(content).openPopup();
        }
    }
    
    // ==================== Drawing Tools ====================
    
    enableDrawing(mode = 'polygon') {
        if (!this.drawControl) {
            this.drawControl = new L.Control.Draw({
                draw: {
                    polygon: mode === 'polygon',
                    rectangle: mode === 'rectangle',
                    circle: false,
                    marker: false,
                    circlemarker: false,
                    polyline: false,
                },
                edit: {
                    featureGroup: this.drawnItems,
                    remove: true,
                },
            });
            this.map.addControl(this.drawControl);
            
            this.map.on(L.Draw.Event.CREATED, (e) => this._onDrawCreated(e));
        }
    }
    
    disableDrawing() {
        if (this.drawControl) {
            this.map.removeControl(this.drawControl);
            this.drawControl = null;
        }
    }
    
    _onDrawCreated(e) {
        const layer = e.layer;
        this.drawnItems.addLayer(layer);
        
        // Get bounds and search waterbodies
        const bounds = layer.getBounds();
        const waterbodiesInArea = this._getWaterbodiesInBounds(bounds);
        
        window.dispatchEvent(new CustomEvent('drawComplete', {
            detail: { layer, bounds, waterbodies: waterbodiesInArea }
        }));
    }
    
    _getWaterbodiesInBounds(bounds) {
        const results = [];
        this.clusterGroup.eachLayer((layer) => {
            if (layer.waterbody && bounds.contains(layer.getLatLng())) {
                results.push(layer.waterbody);
            }
        });
        return results;
    }
    
    // ==================== Hover Preview ====================
    
    _hoverPreviewEl = null;
    
    _showHoverPreview(waterbody, latlng) {
        if (this._hoverPreviewEl) return;
        
        const verdict = waterbody.verdict;
        const verdictConfig = window.AQUATWIN_CONFIG?.VERDICT?.[verdict] || {};
        const typeConfig = window.AQUATWIN_CONFIG?.WATER_BODY_TYPE?.[waterbody.water_body_type] || {};
        
        this._hoverPreviewEl = document.createElement('div');
        this._hoverPreviewEl.className = 'hover-preview';
        this._hoverPreviewEl.innerHTML = `
            <strong>${waterbody.name}</strong>
            <span class="verdict-badge verdict-${verdict}">${verdictConfig.label || verdict}</span>
            <br><small>${typeConfig.label || waterbody.water_body_type}</small>
            ${waterbody.wqi !== null ? `<br><strong>WQI:</strong> ${waterbody.wqi} (${waterbody.wqi_category || 'N/A'})` : ''}
        `;
        
        document.body.appendChild(this._hoverPreviewEl);
        this._positionHoverPreview(latlng);
    }
    
    _positionHoverPreview(latlng) {
        if (!this._hoverPreviewEl) return;
        
        const point = this.map.latLngToContainerPoint(latlng);
        this._hoverPreviewEl.style.left = `${point.x + 16}px`;
        this._hoverPreviewEl.style.top = `${point.y - 40}px`;
    }
    
    _hideHoverPreview() {
        if (this._hoverPreviewEl) {
            this._hoverPreviewEl.remove();
            this._hoverPreviewEl = null;
        }
    }
    
    // ==================== Map Events ====================
    
    _onMapClick(e) {
        // Close any open popups
        this._hidePopups();
        
        // Emit click event for pin placement
        window.dispatchEvent(new CustomEvent('mapClick', { detail: { lat: e.latlng.lat, lng: e.latlng.lng } }));
    }
    
    _onMapTap(e) {
        // Mobile tap handling
        this._onMapClick(e);
    }
    
    _hidePopups() {
        this.map.closePopup();
        this._hideHoverPreview();
    }
    
    _updateCoordinates(e) {
        const coordsEl = document.getElementById('map-coordinates');
        if (coordsEl) {
            coordsEl.textContent = `${e.latlng.lat.toFixed(6)}, ${e.latlng.lng.toFixed(6)}`;
        }
    }
    
    _updateZoomDisplay() {
        // Could update zoom level display
    }
    
    // ==================== URL State ====================
    
    _updateURL(params = {}) {
        const center = this.map.getCenter();
        const zoom = this.map.getZoom();
        
        const urlParams = new URLSearchParams({
            lat: center.lat.toFixed(6),
            lng: center.lng.toFixed(6),
            zoom: zoom.toString(),
            ...params,
        });
        
        const newURL = `${window.location.pathname}?${urlParams.toString()}`;
        window.history.replaceState({}, '', newURL);
    }
    
    // ==================== Utility Methods ====================
    
    fitBounds(bounds, padding = 0.1) {
        this.map.fitBounds(bounds, { padding: [padding * 100, padding * 100] });
    }
    
    setView(lat, lng, zoom) {
        this.map.setView([lat, lng], zoom);
    }
    
    getBounds() {
        return this.map.getBounds();
    }
    
    getCenter() {
        return this.map.getCenter();
    }
    
    getZoom() {
        return this.map.getZoom();
    }
    
    // Restore view from URL
    restoreFromURL() {
        const params = new URLSearchParams(window.location.search);
        const lat = parseFloat(params.get('lat'));
        const lng = parseFloat(params.get('lng'));
        const zoom = parseInt(params.get('zoom'));
        const wb = params.get('wb');
        
        if (!isNaN(lat) && !isNaN(lng)) {
            const zoomLevel = isNaN(zoom) ? this.options.zoom : zoom;
            this.map.setView([lat, lng], zoomLevel);
        }
        
        if (wb) {
            // Waterbody will be selected by UI module
            window.dispatchEvent(new CustomEvent('restoreWaterbody', { detail: { waterbodyId: wb } }));
        }
    }
    
    // Cleanup
    destroy() {
        if (this.map) {
            this.map.remove();
            this.map = null;
        }
    }
}

// Export for global access
window.AquaTwinMap = AquaTwinMap;