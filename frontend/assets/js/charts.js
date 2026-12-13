/**
 * AquaTwin v2 Charts Module
 * Handles Plotly.js chart creation and updates
 */
class AquaTwinCharts {
    constructor() {
        this.charts = new Map();
        this.defaultConfig = {
            responsive: true,
            displayModeBar: false,
            staticPlot: false,
        };
    }
    
    // ==================== Time Series Chart ====================
    
    createTimeSeriesChart(containerId, data, options = {}) {
        const container = document.getElementById(containerId);
        if (!container) return null;
        
        const traces = [];
        
        // Historical data
        if (data.historical) {
            traces.push({
                x: data.historical.timestamps,
                y: data.historical.values,
                mode: 'lines+markers',
                name: 'Historical',
                line: { color: '#95a5a6', width: 2, dash: 'dot' },
                marker: { size: 4 },
                hovertemplate: '%{x|%b %Y}: %{y:.3f}<extra></extra>',
            });
        }
        
        // Forecast
        if (data.forecast) {
            traces.push({
                x: data.forecast.timestamps,
                y: data.forecast.values,
                mode: 'lines+markers',
                name: 'Forecast',
                line: { color: '#2c5f8a', width: 3 },
                marker: { size: 6 },
                hovertemplate: '%{x|%b %Y}: %{y:.3f}<extra></extra>',
            });
            
            // Confidence intervals
            if (data.forecast.lower_95 && data.forecast.upper_95) {
                traces.push({
                    x: [...data.forecast.timestamps, ...data.forecast.timestamps.slice().reverse()],
                    y: [...data.forecast.upper_95, ...data.forecast.lower_95.slice().reverse()],
                    fill: 'toself',
                    fillcolor: 'rgba(44, 95, 138, 0.15)',
                    line: { color: 'rgba(255,255,255,0)' },
                    name: '95% CI',
                    showlegend: true,
                    hoverinfo: 'skip',
                });
            }
            
            if (data.forecast.lower_80 && data.forecast.upper_80) {
                traces.push({
                    x: [...data.forecast.timestamps, ...data.forecast.timestamps.slice().reverse()],
                    y: [...data.forecast.upper_80, ...data.forecast.lower_80.slice().reverse()],
                    fill: 'toself',
                    fillcolor: 'rgba(44, 95, 138, 0.25)',
                    line: { color: 'rgba(255,255,255,0)' },
                    name: '80% CI',
                    showlegend: true,
                    hoverinfo: 'skip',
                });
            }
        }
        
        const layout = {
            title: {
                text: options.title || '',
                font: { size: 14, color: '#2c5f8a' },
                x: 0.02,
            },
            xaxis: {
                title: options.xTitle || 'Date',
                type: 'date',
                tickformat: '%b %Y',
                tickangle: -45,
                gridcolor: '#e0e0e0',
                zerolinecolor: '#e0e0e0',
            },
            yaxis: {
                title: options.yTitle || 'Value',
                gridcolor: '#e0e0e0',
                zerolinecolor: '#e0e0e0',
            },
            hovermode: 'x unified',
            legend: {
                orientation: 'h',
                yanchor: 'bottom',
                y: 1.02,
                xanchor: 'right',
                x: 1,
                font: { size: 11 },
            },
            margin: { t: 40, r: 20, b: 50, l: 60 },
            template: 'plotly_white',
            dragmode: 'zoom',
        };
        
        const config = {
            ...this.defaultConfig,
            displayModeBar: true,
            modeBarButtonsToRemove: ['lasso2d', 'select2d', 'autoScale2d'],
            toImageButtonOptions: {
                format: 'png',
                filename: 'aquatwin_forecast',
                height: 400,
                width: 600,
                scale: 2,
            },
        };
        
        Plotly.newPlot(container, traces, layout, config)
            .then(() => {
                this.charts.set(containerId, { container, data: traces, layout });
            })
            .catch(err => console.error('Plotly error:', err));
        
        return containerId;
    }
    
    updateTimeSeriesChart(containerId, data, options = {}) {
        const chart = this.charts.get(containerId);
        if (!chart) return this.createTimeSeriesChart(containerId, data, options);
        
        const update = {};
        
        // Update historical trace
        if (data.historical) {
            update[`x[0]`] = data.historical.timestamps;
            update[`y[0]`] = data.historical.values;
        }
        
        // Update forecast trace
        if (data.forecast) {
            update[`x[1]`] = data.forecast.timestamps;
            update[`y[1]`] = data.forecast.values;
            
            if (data.forecast.lower_95 && data.forecast.upper_95) {
                update[`x[2]`] = [...data.forecast.timestamps, ...data.forecast.timestamps.slice().reverse()];
                update[`y[2]`] = [...data.forecast.upper_95, ...data.forecast.lower_95.slice().reverse()];
            }
            if (data.forecast.lower_80 && data.forecast.upper_80) {
                update[`x[3]`] = [...data.forecast.timestamps, ...data.forecast.timestamps.slice().reverse()];
                update[`y[3]`] = [...data.forecast.upper_80, ...data.forecast.lower_80.slice().reverse()];
            }
        }
        
        Plotly.relayout(chart.container, update).catch(err => console.error('Plotly update error:', err));
    }
    
    // ==================== Seasonal Pattern Chart ====================
    
    createSeasonalChart(containerId, data, options = {}) {
        const container = document.getElementById(containerId);
        if (!container) return null;
        
        const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
        
        const traces = Object.entries(data).map(([param, values], index) => {
            const colors = ['#2c5f8a', '#e74c3c', '#27ae60', '#f39c12', '#9b59b6', '#1abc9c'];
            return {
                x: months,
                y: values.map(v => v || 0),
                mode: 'lines+markers',
                name: param,
                line: { color: colors[index % colors.length], width: 2 },
                marker: { size: 5 },
                hovertemplate: `${param}: %{y:.3f}<extra></extra>`,
            };
        });
        
        const layout = {
            title: { text: options.title || 'Seasonal Patterns', font: { size: 14, color: '#2c5f8a' }, x: 0.02 },
            xaxis: { title: 'Month', gridcolor: '#e0e0e0' },
            yaxis: { title: options.yTitle || 'Value', gridcolor: '#e0e0e0' },
            hovermode: 'x unified',
            legend: { orientation: 'h', yanchor: 'bottom', y: 1.02, xanchor: 'right', x: 1 },
            margin: { t: 40, r: 20, b: 40, l: 60 },
            template: 'plotly_white',
            height: options.height || 300,
        };
        
        Plotly.newPlot(container, traces, layout, this.defaultConfig)
            .then(() => this.charts.set(containerId, { container, data: traces, layout }))
            .catch(err => console.error('Plotly error:', err));
        
        return containerId;
    }
    
    // ==================== Bar Chart (Ranking) ====================
    
    createRankingChart(containerId, data, options = {}) {
        const container = document.getElementById(containerId);
        if (!container) return null;
        
        // Sort by WQI (ascending = better)
        const sorted = [...data].sort((a, b) => (a.wqi || 0) - (b.wqi || 0));
        
        const trace = {
            x: sorted.map(d => d.wqi || 0),
            y: sorted.map(d => d.waterbody_id || d.name),
            type: 'bar',
            orientation: 'h',
            marker: {
                color: sorted.map(d => {
                    const wqi = d.wqi || 0;
                    if (wqi <= 25) return '#27ae60';
                    if (wqi <= 50) return '#2ecc71';
                    if (wqi <= 75) return '#f39c12';
                    if (wqi <= 100) return '#e67e22';
                    return '#c0392b';
                }),
            },
            hovertemplate: '%{y}: WQI %{x:.1f}<extra></extra>',
        };
        
        const layout = {
            title: { text: options.title || 'WQI Ranking', font: { size: 14, color: '#2c5f8a' }, x: 0.02 },
            xaxis: { title: 'WQI (lower is better)', gridcolor: '#e0e0e0' },
            yaxis: { title: '', autorange: 'reversed', automargin: true, gridcolor: '#e0e0e0' },
            margin: { t: 40, r: 20, b: 40, l: 175 },
            template: 'plotly_white',
            height: Math.max(300, sorted.length * 35 + 100),
        };
        
        Plotly.newPlot(container, [trace], layout, this.defaultConfig)
            .then(() => this.charts.set(containerId, { container, data: [trace], layout }))
            .catch(err => console.error('Plotly error:', err));
        
        return containerId;
    }
    
    // ==================== Gauge Chart (WQI) ====================
    
    createGaugeChart(containerId, value, options = {}) {
        const container = document.getElementById(containerId);
        if (!container) return null;
        
        // Determine color based on WQI
        let color = '#27ae60';
        if (value > 100) color = '#c0392b';
        else if (value > 75) color = '#e67e22';
        else if (value > 50) color = '#f39c12';
        else if (value > 25) color = '#2ecc71';
        
        const trace = {
            type: 'indicator',
            mode: 'gauge+number',
            value: value,
            domain: { x: [0, 1], y: [0, 1] },
            title: { text: options.title || 'WQI', font: { size: 16, color: '#2c5f8a' } },
            gauge: {
                axis: { range: [null, options.max || 150], tickwidth: 1, tickcolor: '#333' },
                bar: { color: color },
                bgcolor: 'white',
                borderwidth: 2,
                bordercolor: '#ccc',
                steps: [
                    { range: [0, 25], color: '#d5f5e3' },
                    { range: [25, 50], color: '#d5f5e3' },
                    { range: [50, 75], color: '#fef9e7' },
                    { range: [75, 100], color: '#fadbd8' },
                    { range: [100, options.max || 150], color: '#fadbd8' },
                ],
                threshold: {
                    line: { color: 'red', width: 4 },
                    thickness: 0.75,
                    value: value,
                },
            },
        };
        
        const layout = {
            margin: { t: 20, r: 20, b: 20, l: 20 },
            height: options.height || 250,
        };
        
        Plotly.newPlot(container, [trace], layout, this.defaultConfig)
            .then(() => this.charts.set(containerId, { container, data: [trace], layout }))
            .catch(err => console.error('Plotly error:', err));
        
        return containerId;
    }
    
    // ==================== Risk Gauge ====================
    
    createRiskGauge(containerId, probability, options = {}) {
        const container = document.getElementById(containerId);
        if (!container) return null;
        
        const riskLevel = options.riskLevel || (probability > 0.7 ? 'high' : probability > 0.4 ? 'medium' : 'low');
        const colors = { low: '#28a745', medium: '#fd7e14', high: '#dc3545' };
        const color = colors[riskLevel] || '#28a745';
        
        const trace = {
            type: 'indicator',
            mode: 'gauge+number',
            value: probability * 100,
            domain: { x: [0, 1], y: [0, 1] },
            title: { text: options.title || 'Bloom Risk', font: { size: 16, color: '#2c5f8a' } },
            number: { suffix: '%' },
            gauge: {
                axis: { range: [0, 100], tickwidth: 1 },
                bar: { color: color },
                bgcolor: 'white',
                borderwidth: 2,
                bordercolor: '#ccc',
                steps: [
                    { range: [0, 30], color: '#d4edda' },
                    { range: [30, 70], color: '#fff3cd' },
                    { range: [70, 100], color: '#f8d7da' },
                ],
                threshold: {
                    line: { color: 'red', width: 4 },
                    thickness: 0.75,
                    value: probability * 100,
                },
            },
        };
        
        const layout = { margin: { t: 20, r: 20, b: 20, l: 20 }, height: options.height || 200 };
        
        Plotly.newPlot(container, [trace], layout, this.defaultConfig)
            .then(() => this.charts.set(containerId, { container, data: [trace], layout }))
            .catch(err => console.error('Plotly error:', err));
        
        return containerId;
    }
    
    // ==================== Adsorbent Ranking Chart ====================
    
    createAdsorbentChart(containerId, data, options = {}) {
        const container = document.getElementById(containerId);
        if (!container) return null;
        
        // Sort by binding energy (most negative first)
        const sorted = [...data].sort((a, b) => (a.binding_energy_kjmol || 0) - (b.binding_energy_kjmol || 0));
        
        const trace = {
            x: sorted.map(d => d.binding_energy_kjmol || 0),
            y: sorted.map(d => d.adsorbent),
            type: 'bar',
            orientation: 'h',
            marker: {
                color: sorted.map(d => d.adsorbent === (options.recommended || sorted[0].adsorbent) ? '#27ae60' : '#3498db'),
            },
            hovertemplate: '%{y}: %{x:.1f} kJ/mol<extra></extra>',
        };
        
        const layout = {
            title: { text: options.title || 'Adsorbent Binding Energy', font: { size: 14, color: '#2c5f8a' }, x: 0.02 },
            xaxis: { title: 'Binding Energy (kJ/mol)', gridcolor: '#e0e0e0' },
            yaxis: { title: '', autorange: 'reversed', gridcolor: '#e0e0e0' },
            margin: { t: 40, r: 20, b: 40, l: 120 },
            template: 'plotly_white',
            height: Math.max(200, sorted.length * 40 + 100),
        };
        
        Plotly.newPlot(container, [trace], layout, this.defaultConfig)
            .then(() => this.charts.set(containerId, { container, data: [trace], layout }))
            .catch(err => console.error('Plotly error:', err));
        
        return containerId;
    }
    
    // ==================== Treatment Cost Chart ====================
    
    createCostChart(containerId, data, options = {}) {
        const container = document.getElementById(containerId);
        if (!container) return null;
        
        const sorted = [...data].sort((a, b) => (a.cost_per_1000L_INR || 0) - (b.cost_per_1000L_INR || 0));
        
        const trace = {
            x: sorted.map(d => d.cost_per_1000L_INR || 0),
            y: sorted.map(d => d.adsorbent),
            type: 'bar',
            orientation: 'h',
            marker: {
                color: sorted.map(d => d.adsorbent === (options.recommended || sorted[0].adsorbent) ? '#27ae60' : '#17a2b8'),
            },
            hovertemplate: '%{y}: ₹%{x:.2f}/1000L<extra></extra>',
        };
        
        const layout = {
            title: { text: options.title || 'Treatment Cost per 1000L', font: { size: 14, color: '#2c5f8a' }, x: 0.02 },
            xaxis: { title: 'Cost (₹)', gridcolor: '#e0e0e0' },
            yaxis: { title: '', autorange: 'reversed', gridcolor: '#e0e0e0' },
            margin: { t: 40, r: 20, b: 40, l: 120 },
            template: 'plotly_white',
            height: Math.max(200, sorted.length * 40 + 100),
        };
        
        Plotly.newPlot(container, [trace], layout, this.defaultConfig)
            .then(() => this.charts.set(containerId, { container, data: [trace], layout }))
            .catch(err => console.error('Plotly error:', err));
        
        return containerId;
    }
    
    // ==================== Utility Methods ====================
    
    destroy(containerId) {
        const chart = this.charts.get(containerId);
        if (chart) {
            Plotly.purge(chart.container);
            this.charts.delete(containerId);
        }
    }
    
    destroyAll() {
        this.charts.forEach((chart, id) => this.destroy(id));
    }
    
    resize(containerId) {
        const chart = this.charts.get(containerId);
        if (chart) {
            Plotly.Plots.resize(chart.container);
        }
    }
    
    // Export to image
    async exportToImage(containerId, format = 'png') {
        const chart = this.charts.get(containerId);
        if (!chart) return null;
        
        try {
            const dataUrl = await Plotly.toImage(chart.container, { format, width: 800, height: 500, scale: 2 });
            return dataUrl;
        } catch (err) {
            console.error('Export failed:', err);
            return null;
        }
    }
    
    // Responsive resize handler
    handleResize() {
        this.charts.forEach((chart, id) => this.resize(id));
    }
}

window.AquaTwinCharts = AquaTwinCharts;