/**
 * AquaTwin v2 API Client
 */
class AquaTwinAPI {
    constructor(baseUrl = window.AQUATWIN_CONFIG?.API_BASE || '/api/v1') {
        this.baseUrl = baseUrl;
        this.cache = new Map();
        this.cacheTimeout = 5 * 60 * 1000; // 5 minutes
    }
    
    async request(endpoint, options = {}) {
        const url = `${this.baseUrl}${endpoint}`;
        const config = {
            headers: {
                'Content-Type': 'application/json',
                ...options.headers,
            },
            ...options,
        };
        
        if (config.body && typeof config.body === 'object') {
            config.body = JSON.stringify(config.body);
        }
        
        const controller = new AbortController();
        const timeoutMs = options.timeoutMs || 25000;
        const timerId = setTimeout(() => controller.abort(), timeoutMs);
        try {
            const response = await fetch(url, { ...config, signal: controller.signal });
            
            if (!response.ok) {
                const text = await response.text().catch(() => '');
                let detail = response.statusText || `HTTP ${response.status}`;
                try {
                    const errJson = JSON.parse(text);
                    if (errJson?.detail) detail = errJson.detail;
                } catch (_) {
                    if (text && text.length < 200) detail = text;
                }
                throw new Error(detail);
            }
            
            return await response.json();
        } catch (error) {
            if (error.name === 'AbortError') {
                throw new Error(`Request timed out (${Math.round(timeoutMs / 1000)}s) for ${endpoint}`);
            }
            console.error(`API Error (${endpoint}):`, error);
            throw error;
        } finally {
            clearTimeout(timerId);
        }
    }
    
    // Cache management
    getCacheKey(endpoint, params = {}) {
        return `${endpoint}?${new URLSearchParams(params).toString()}`;
    }
    
    getCached(key) {
        const entry = this.cache.get(key);
        if (entry && Date.now() - entry.timestamp < this.cacheTimeout) {
            return entry.data;
        }
        this.cache.delete(key);
        return null;
    }
    
    setCache(key, data) {
        this.cache.set(key, { data, timestamp: Date.now() });
    }
    
    async getCachedRequest(endpoint, params = {}) {
        const key = this.getCacheKey(endpoint, params);
        const cached = this.getCached(key);
        if (cached) return cached;
        
        const queryString = new URLSearchParams(params).toString();
        const url = queryString ? `${endpoint}?${queryString}` : endpoint;
        const data = await this.request(url);
        this.setCache(key, data);
        return data;
    }
    
    invalidateCache(pattern = '') {
        for (const key of this.cache.keys()) {
            if (key.includes(pattern)) {
                this.cache.delete(key);
            }
        }
    }
    
    clearCache() {
        this.cache.clear();
    }
    
    // ==================== Waterbodies API ====================
    
    async getWaterbodies(params = {}) {
        return this.getCachedRequest('/waterbodies', params);
    }
    
    async getWaterbody(id) {
        return this.request(`/waterbodies/${id}`);
    }
    
    async getWaterbodyParameters(id) {
        return this.request(`/waterbodies/${id}/parameters`);
    }
    
    async getNearbyWaterbodies(lat, lng, maxDistanceKm = 25) {
        return this.getCachedRequest('/waterbodies/nearby', {
            lat: lat.toString(),
            lng: lng.toString(),
            max_distance_km: maxDistanceKm.toString(),
        });
    }
    
    async searchWaterbodies(searchRequest) {
        return this.request('/waterbodies/search', {
            method: 'POST',
            body: searchRequest,
        });
    }
    
    async getSatelliteData(waterbodyId, years = 7) {
        return this.request(`/waterbodies/${waterbodyId}/satellite?years=${years}`);
    }
    
    // ==================== Analysis API ====================
    
    async getUsabilityVerdict(waterbodyId, years = 7) {
        return this.getCachedRequest(`/analysis/${waterbodyId}/verdict`, { years: years.toString() });
    }
    
    async getContaminantReport(waterbodyId, years = 7) {
        return this.getCachedRequest(`/analysis/${waterbodyId}/contaminants`, { years: years.toString() });
    }
    
    async getGeochemicalExplanation(waterbodyId, latestOnly = true) {
        return this.getCachedRequest(`/analysis/${waterbodyId}/geochem`, { 
            latest_only: latestOnly.toString() 
        });
    }
    
    async getWQI(waterbodyId, method = 'arithmetic') {
        return this.getCachedRequest(`/analysis/${waterbodyId}/wqi`, { method });
    }
    
    async getRanking(regionType, regionValue, method = 'arithmetic', state = 'Karnataka') {
        if (regionType === 'district') {
            return this.request(`/analysis/ranking/district/${encodeURIComponent(state)}/${encodeURIComponent(regionValue)}?method=${method}`);
        }
        return this.request(`/analysis/ranking/${regionType}/${encodeURIComponent(regionValue)}?method=${method}`);
    }

    async getAnomalies(waterbodyId, lookbackMonths = 6) {
        return this.getCachedRequest(`/analysis/${waterbodyId}/anomalies`, {
            lookback_months: lookbackMonths.toString(),
        });
    }

    async getPollutionSources(waterbodyId) {
        return this.getCachedRequest(`/analysis/${waterbodyId}/sources`);
    }

    async getPinReport(lat, lng, years = 5, options = {}) {
        const params = new URLSearchParams({
            lat: lat.toString(),
            lng: lng.toString(),
            years: years.toString(),
        });
        if (options.radiusKm) params.append('radius_km', options.radiusKm.toString());
        if (options.waterbodyId) params.append('waterbody_id', options.waterbodyId);
        if (options.preferType) params.append('prefer_type', options.preferType);
        return this.request(`/analysis/pin-report?${params.toString()}`);
    }

    getPinReportPreviewUrl(lat, lng, years = 5, options = {}) {
        const params = new URLSearchParams({ lat: lat.toString(), lng: lng.toString(), years: years.toString() });
        if (options.waterbodyId) params.append('waterbody_id', options.waterbodyId);
        if (options.preferType) params.append('prefer_type', options.preferType);
        return `${this.baseUrl}/reports/pin/preview?${params.toString()}`;
    }

    getPinReportDownloadUrl(lat, lng, years = 5, options = {}) {
        const params = new URLSearchParams({ lat: lat.toString(), lng: lng.toString(), years: years.toString() });
        if (options.waterbodyId) params.append('waterbody_id', options.waterbodyId);
        if (options.preferType) params.append('prefer_type', options.preferType);
        return `${this.baseUrl}/reports/pin/download?${params.toString()}`;
    }

    async getJudgmentStandards() {
        return this.getCachedRequest('/analysis/standards');
    }

    async getWQIDirectory(options = {}) {
        const params = new URLSearchParams({
            lat: (options.lat ?? 12.9716).toString(),
            lng: (options.lng ?? 77.5946).toString(),
            years: (options.years ?? 5).toString(),
            include_internet: (options.includeInternet !== false).toString(),
        });
        if (options.search) params.append('search', options.search);
        if (options.waterBodyType) params.append('water_body_type', options.waterBodyType);
        return this.request(`/analysis/wqi-directory?${params.toString()}`);
    }
    
    // ==================== Forecast API ====================
    
    async getForecast(waterbodyId, params = {}) {
        const queryParams = new URLSearchParams(params).toString();
        return this.request(`/forecast/${waterbodyId}?${queryParams}`);
    }
    
    async getParameterForecast(waterbodyId, parameter, params = {}) {
        const queryParams = new URLSearchParams(params).toString();
        return this.request(`/forecast/${waterbodyId}/${parameter}?${queryParams}`);
    }
    
    async getForecastValidation(waterbodyId, parameter, testYears = 1) {
        return this.request(`/forecast/${waterbodyId}/validation?parameter=${parameter}&test_years=${testYears}`);
    }
    
    // ==================== Treatment API ====================
    
    async designTreatment(waterbodyId, contaminant, concentration = null) {
        const params = new URLSearchParams({ contaminant });
        if (concentration !== null) params.append('concentration', concentration);
        return this.request(`/treatment/${waterbodyId}/design?${params}`);
    }
    
    async rankAdsorbents(waterbodyId, contaminant) {
        return this.getCachedRequest(`/treatment/${waterbodyId}/adsorbents/ranking`, { contaminant });
    }
    
    async estimateCost(waterbodyId, contaminant, volumeLiters = 1000, concentration = null) {
        const params = new URLSearchParams({ 
            contaminant, 
            volume_liters: volumeLiters.toString() 
        });
        if (concentration !== null) params.append('concentration', concentration);
        return this.request(`/treatment/${waterbodyId}/cost-estimate?${params}`);
    }
    
    // ==================== Health API ====================
    
    async getHealthRisk(waterbodyId) {
        return this.getCachedRequest(`/health/${waterbodyId}`);
    }
    
    async getHealthSummary(waterbodyId) {
        return this.getCachedRequest(`/health/${waterbodyId}/summary`);
    }
    
    // ==================== Bloom API ====================
    
    async getBloomRisk(waterbodyId, forecastDays = 14) {
        return this.request(`/bloom/${waterbodyId}?forecast_days=${forecastDays}`);
    }
    
    // ==================== What-If API ====================
    
    async getWhatIfScenarios() {
        return this.getCachedRequest('/whatif/scenarios');
    }
    
    async runWhatIfScenario(waterbodyId, scenarioId, customMultipliers = null) {
        const params = new URLSearchParams({ scenario_id: scenarioId });
        if (customMultipliers) {
            params.append('custom_multipliers', JSON.stringify(customMultipliers));
        }
        return this.request(`/whatif/${waterbodyId}?${params}`);
    }
    
    // ==================== Reports API ====================
    
    async generateReport(reportRequest) {
        return this.request('/reports/generate', {
            method: 'POST',
            body: reportRequest,
        });
    }
    
    async downloadReport(reportId) {
        const response = await fetch(`${this.baseUrl}/reports/download/${reportId}`);
        if (!response.ok) throw new Error('Failed to download report');
        return response.blob();
    }
    
    async previewReport(waterbodyId, format = 'html') {
        const response = await fetch(`${this.baseUrl}/reports/${waterbodyId}/preview?format=${format}`);
        if (!response.ok) throw new Error('Failed to preview report');
        return format === 'html' ? response.text() : response.blob();
    }
    
    // ==================== Search API ====================
    
    async search(params) {
        return this.request('/search', {
            method: 'POST',
            body: params,
        });
    }
    
    // ==================== Utility Methods ====================
    
    async healthCheck() {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 5000);
        try {
            const response = await fetch('/health', { signal: controller.signal });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            return response.json();
        } finally {
            clearTimeout(timer);
        }
    }
}

// Export class and singleton instances
window.AquaTwinAPI = AquaTwinAPI;
window.AquaTwinAPIClass = AquaTwinAPI;
window.aquaTwinAPI = new AquaTwinAPI();