/**
 * AquaTwin v2 Frontend Configuration
 */
window.AQUATWIN_CONFIG = {
    // API base URL - adjust for deployment
    API_BASE: '/api/v1',
    
    // Map configuration
    MAP: {
        DEFAULT_CENTER: [12.97, 77.59], // Bengaluru
        DEFAULT_ZOOM: 10,
        MIN_ZOOM: 3,
        MAX_ZOOM: 19,
        TILE_URL: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
        TILE_ATTRIBUTION: '© OpenStreetMap contributors',
        SATELLITE_TILE_URL: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
        SATELLITE_ATTRIBUTION: 'Tiles © Esri — Source: Esri, i-cubed, USDA, USGS, AEX, GeoEye, Getmapping, Aerogrid, IGN, IGP, UPR-EGP, and the GIS User Community',
    },
    
    // Layer options
    LAYERS: {
        STREET: 'street',
        SATELLITE: 'satellite',
        WQI: 'wqi',
        ANOMALIES: 'anomalies',
    },
    
    // Verdict colors and icons
    VERDICT: {
        drinking: { color: '#28a745', icon: '💧', label: 'Drinking', description: 'Safe for drinking after conventional treatment' },
        bathing: { color: '#17a2b8', icon: '🏊', label: 'Bathing', description: 'Safe for bathing; not safe for drinking' },
        irrigation: { color: '#ffc107', icon: '🌾', label: 'Irrigation', description: 'Safe for irrigation; not safe for bathing or drinking' },
        fishing: { color: '#6f42c1', icon: '🎣', label: 'Fishing', description: 'Supports aquatic life/fishing; not safe for human use' },
        not_usable: { color: '#dc3545', icon: '⛔', label: 'Not Usable', description: 'Not safe for any designated use' },
    },
    
    // Tier badges
    TIER: {
        measured: { label: 'Measured', color: '#28a745' },
        satellite_derived: { label: 'Satellite-Derived', color: '#17a2b8' },
        interpolated: { label: 'Interpolated', color: '#ffc107' },
        modelled: { label: 'Modelled', color: '#6f42c1' },
        estimated: { label: 'Estimated', color: '#fd7e14' },
    },
    
    // Risk levels
    RISK: {
        negligible: { label: 'Negligible', color: '#28a745' },
        low: { label: 'Low', color: '#28a745' },
        moderate: { label: 'Moderate', color: '#fd7e14' },
        high: { label: 'High', color: '#dc3545' },
    },
    
    // Confidence levels
    CONFIDENCE: {
        high: { label: 'High', color: '#28a745' },
        medium: { label: 'Medium', color: '#fd7e14' },
        low: { label: 'Low', color: '#dc3545' },
        insufficient: { label: 'Insufficient', color: '#6c757d' },
    },
    
    // Water body types
    WATER_BODY_TYPE: {
        lake: { label: 'Lake', icon: '🏞️', color: '#2ecc71' },
        river: { label: 'River', icon: '🏞️', color: '#3498db' },
        reservoir: { label: 'Reservoir', icon: '🏞️', color: '#f39c12' },
        groundwater: { label: 'Groundwater', icon: '🚰', color: '#9b59b6' },
        borewell: { label: 'Borewell', icon: '🚰', color: '#8e44ad' },
        unknown: { label: 'Unknown', icon: '🏞️', color: '#95a5a6' },
    },
    
    // Seasons
    SEASONS: {
        pre_monsoon: { label: 'Pre-Monsoon (Mar-May)', months: [3,4,5] },
        monsoon: { label: 'Monsoon (Jun-Sep)', months: [6,7,8,9] },
        post_monsoon: { label: 'Post-Monsoon (Oct-Nov)', months: [10,11] },
        winter: { label: 'Winter (Dec-Feb)', months: [12,1,2] },
    },
    
    // Risk levels for bloom
    BLOOM_RISK: {
        low: { label: 'Low', color: '#28a745', description: 'Low probability of algal bloom' },
        medium: { label: 'Medium', color: '#fd7e14', description: 'Moderate probability - monitor conditions' },
        high: { label: 'High', color: '#dc3545', description: 'High probability - take precautions' },
    },
    
    // What-if scenarios
    WHATIF_SCENARIOS: [
        { id: 'sewage_reduction_50', name: '50% Sewage Reduction', description: 'Reduce sewage inflow by 50%' },
        { id: 'sewage_reduction_80', name: '80% Sewage Reduction', description: 'Reduce sewage inflow by 80%' },
        { id: 'wetland_buffer', name: 'Wetland Buffer', description: 'Constructed wetland buffer zone' },
        { id: 'aeration', name: 'Lake Aeration', description: 'Install aeration system' },
        { id: 'alum_treatment', name: 'Alum Treatment', description: 'Alum treatment for phosphorus binding' },
        { id: 'buffer_strips', name: 'Buffer Strips', description: 'Vegetated buffer strips' },
        { id: 'desilting', name: 'Desilting', description: 'Lake desilting to reduce internal loading' },
    ],
    
    // Default forecast horizon
    FORECAST_HORIZON_MONTHS: 12,
    
    // Polling intervals
    POLLING: {
        REPORT_STATUS: 3000, // ms
    },
    
    // Local storage keys
    STORAGE_KEYS: {
        THEME: 'aquatwin_theme',
        FAVORITES: 'aquatwin_favorites',
        RECENT_SEARCHES: 'aquatwin_recent_searches',
        MAP_VIEW: 'aquatwin_map_view',
        ONBOARDING_COMPLETE: 'aquatwin_onboarding_complete',
    },
    
    // Debounce delays
    DEBOUNCE: {
        SEARCH: 300,
        MAP_MOVE: 300,
        RESIZE: 150,
    },
    
    // Map marker clustering
    CLUSTER: {
        MAX_ZOOM: 14,
        RADIUS: 80,
        SPIDERFY_ON_MAX_ZOOM: true,
        SHOW_COVERAGE_ON_HOVER: true,
    },
    
    // Touch targets
    TOUCH_TARGET: 44,
    
    // Date formats
    DATE_FORMATS: {
        SHORT: 'MMM YYYY',
        LONG: 'MMMM D, YYYY',
        ISO: 'YYYY-MM-DD',
        DATETIME: 'YYYY-MM-DD HH:mm',
    },
    
    // Number formats
    NUMBER_FORMATS: {
        PRECISION_1: 1,
        PRECISION_2: 2,
        PRECISION_3: 3,
    },
};