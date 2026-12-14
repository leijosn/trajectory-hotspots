// API基础URL
const API_BASE = 'http://localhost:5000/api';

// 全局变量
let map = null;
let currentHotspots = [];
let charts = {};

// 页面加载时初始化
document.addEventListener('DOMContentLoaded', function() {
    loadDatasets();
    initMap();
    
    // 绑定表单提交事件
    document.getElementById('csv-upload-form').addEventListener('submit', handleCsvUpload);
    document.getElementById('api-import-form').addEventListener('submit', handleApiImport);
    document.getElementById('clustering-form').addEventListener('submit', handleClustering);
});

// 切换标签页
function switchTab(tabName) {
    // 隐藏所有标签页
    document.querySelectorAll('.tab-content').forEach(tab => {
        tab.classList.remove('active');
    });
    
    // 移除所有按钮的active状态
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.classList.remove('active');
    });
    
    // 显示选中的标签页
    document.getElementById(tabName + '-tab').classList.add('active');
    event.target.classList.add('active');
    
    // 根据标签页加载数据
    if (tabName === 'data') {
        loadDatasets();
    } else if (tabName === 'analysis') {
        loadDatasetsForAnalysis();
    } else if (tabName === 'visualization') {
        loadDatasetsForViz();
    } else if (tabName === 'report') {
        loadDatasetsForReport();
    }
}

// ========== 数据管理 ==========

// 加载数据集列表
async function loadDatasets() {
    try {
        const response = await fetch(`${API_BASE}/datasets`);
        const result = await response.json();
        
        if (result.success) {
            displayDatasets(result.data);
        } else {
            showError('加载数据集失败: ' + result.error);
        }
    } catch (error) {
        showError('网络错误: ' + error.message);
    }
}

// 显示数据集列表
function displayDatasets(datasets) {
    const container = document.getElementById('dataset-list');
    
    if (datasets.length === 0) {
        container.innerHTML = '<p>暂无数据集，请先导入数据</p>';
        return;
    }
    
    container.innerHTML = datasets.map(ds => `
        <div class="dataset-item">
            <h4>${ds.name}</h4>
            <p><strong>来源:</strong> ${ds.source_type}</p>
            <p><strong>记录数:</strong> ${ds.row_count}</p>
            <p><strong>时间范围:</strong> ${ds.time_span.start || 'N/A'} ~ ${ds.time_span.end || 'N/A'}</p>
            <p><strong>创建时间:</strong> ${ds.created_at || 'N/A'}</p>
        </div>
    `).join('');
}

// 处理CSV上传
async function handleCsvUpload(e) {
    e.preventDefault();
    
    const formData = new FormData();
    const fileInput = document.getElementById('csv-file');
    const nameInput = document.getElementById('dataset-name');
    
    if (!fileInput.files[0]) {
        showError('请选择文件');
        return;
    }
    
    formData.append('file', fileInput.files[0]);
    formData.append('name', nameInput.value || fileInput.files[0].name);
    
    try {
        const response = await fetch(`${API_BASE}/datasets`, {
            method: 'POST',
            body: formData
        });
        
        const result = await response.json();
        
        if (result.success) {
            showSuccess('数据导入成功！数据集ID: ' + result.dataset_id);
            loadDatasets();
            fileInput.value = '';
            nameInput.value = '';
        } else {
            showError('导入失败: ' + result.error);
        }
    } catch (error) {
        showError('上传失败: ' + error.message);
    }
}

// 处理API导入
async function handleApiImport(e) {
    e.preventDefault();
    
    const apiUrl = document.getElementById('api-url').value;
    const datasetName = document.getElementById('api-dataset-name').value;
    
    try {
        const response = await fetch(`${API_BASE}/datasets/api`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                api_url: apiUrl,
                name: datasetName
            })
        });
        
        const result = await response.json();
        
        if (result.success) {
            showSuccess('数据导入成功！数据集ID: ' + result.dataset_id);
            loadDatasets();
            document.getElementById('api-url').value = '';
            document.getElementById('api-dataset-name').value = '';
        } else {
            showError('导入失败: ' + result.error);
        }
    } catch (error) {
        showError('导入失败: ' + error.message);
    }
}

// ========== 聚类分析 ==========

// 加载数据集到分析下拉框
async function loadDatasetsForAnalysis() {
    try {
        const response = await fetch(`${API_BASE}/datasets`);
        const result = await response.json();
        
        if (result.success) {
            const select = document.getElementById('analysis-dataset');
            select.innerHTML = '<option value="">请选择数据集</option>' +
                result.data.map(ds => 
                    `<option value="${ds.id}">${ds.name} (${ds.row_count}条记录)</option>`
                ).join('');
        }
    } catch (error) {
        showError('加载数据集失败: ' + error.message);
    }
}

// 处理聚类分析
async function handleClustering(e) {
    e.preventDefault();
    
    const datasetId = document.getElementById('analysis-dataset').value;
    const algorithmCheckboxes = document.querySelectorAll('input[name="algorithm"]:checked');
    
    if (!datasetId) {
        showError('请选择数据集');
        return;
    }
    
    if (algorithmCheckboxes.length === 0) {
        showError('请至少选择一个算法');
        return;
    }
    
    const algorithms = Array.from(algorithmCheckboxes).map(cb => cb.value);
    
    try {
        showLoading('clustering-results', '正在分析，请稍候...');
        
        const response = await fetch(`${API_BASE}/datasets/${datasetId}/cluster`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                algorithms: algorithms
            })
        });
        
        const result = await response.json();
        
        if (result.success) {
            displayClusteringResults(result.results);
            loadClusteringResultsForSuggestion();
        } else {
            showError('分析失败: ' + result.error);
        }
    } catch (error) {
        showError('分析失败: ' + error.message);
    }
}

// 显示聚类结果
function displayClusteringResults(results) {
    const container = document.getElementById('clustering-results');
    
    container.innerHTML = Object.entries(results).map(([algo, result]) => {
        if (result.error) {
            return `<div class="error">${algo}: ${result.error}</div>`;
        }
        
        return `
            <div class="result-item">
                <h4>${algo.toUpperCase()} 算法结果</h4>
                <div class="metrics">
                    <div class="metric-item">
                        <div class="label">簇数</div>
                        <div class="value">${result.n_clusters}</div>
                    </div>
                    <div class="metric-item">
                        <div class="label">噪声比例</div>
                        <div class="value">${(result.noise_ratio * 100).toFixed(2)}%</div>
                    </div>
                    <div class="metric-item">
                        <div class="label">轮廓系数</div>
                        <div class="value">${result.silhouette_score !== null ? result.silhouette_score.toFixed(4) : 'N/A'}</div>
                    </div>
                    <div class="metric-item">
                        <div class="label">DBI指标</div>
                        <div class="value">${result.davies_bouldin_score !== null ? result.davies_bouldin_score.toFixed(4) : 'N/A'}</div>
                    </div>
                    <div class="metric-item">
                        <div class="label">执行时间</div>
                        <div class="value">${result.execution_time.toFixed(2)}s</div>
                    </div>
                    <div class="metric-item">
                        <div class="label">热点数</div>
                        <div class="value">${result.hotspots ? result.hotspots.length : 0}</div>
                    </div>
                </div>
            </div>
        `;
    }).join('');
}

// 加载聚类结果到建议下拉框
async function loadClusteringResultsForSuggestion() {
    const datasetId = document.getElementById('analysis-dataset').value;
    if (!datasetId) return;
    
    try {
        const response = await fetch(`${API_BASE}/clustering-results?dataset_id=${datasetId}`);
        const result = await response.json();
        
        if (result.success) {
            const select = document.getElementById('suggestion-result-select');
            select.innerHTML = '<option value="">请选择聚类结果</option>' +
                result.data.map(r => 
                    `<option value="${r.id}">${r.algorithm} (${r.n_clusters}簇, ${r.execution_time.toFixed(2)}s)</option>`
                ).join('');
        }
    } catch (error) {
        console.error('加载聚类结果失败:', error);
    }
}

// 生成LLM建议
async function generateSuggestion() {
    const resultId = document.getElementById('suggestion-result-select').value;
    const provider = document.getElementById('llm-provider').value;
    
    if (!resultId) {
        showError('请选择聚类结果');
        return;
    }
    
    try {
        const suggestionBox = document.querySelector('.suggestion-box');
        if (!suggestionBox) {
            showError('找不到建议显示区域');
            return;
        }
        suggestionBox.innerHTML = '<p>正在生成建议，请稍候...</p>';
        
        const response = await fetch(`${API_BASE}/clustering-results/${resultId}/suggest`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                provider: provider
            })
        });
        
        const result = await response.json();
        
        if (result.success) {
            suggestionBox.innerHTML = `
                <h4>智能建议 (${result.provider})</h4>
                <p>${result.suggestion.replace(/\n/g, '<br>')}</p>
            `;
        } else {
            showError('生成建议失败: ' + (result.error || '未知错误'));
            suggestionBox.innerHTML = '';
        }
    } catch (error) {
        showError('生成建议失败: ' + error.message);
    }
}

// ========== 可视化 ==========

// 加载数据集到可视化下拉框
async function loadDatasetsForViz() {
    try {
        const response = await fetch(`${API_BASE}/datasets`);
        const result = await response.json();
        
        if (result.success) {
            const select = document.getElementById('viz-dataset');
            select.innerHTML = '<option value="">请选择数据集</option>' +
                result.data.map(ds => 
                    `<option value="${ds.id}">${ds.name}</option>`
                ).join('');
        }
    } catch (error) {
        console.error('加载数据集失败:', error);
    }
}

// 加载聚类结果
async function loadClusteringResults() {
    const datasetId = document.getElementById('viz-dataset').value;
    if (!datasetId) return;
    
    try {
        const response = await fetch(`${API_BASE}/clustering-results?dataset_id=${datasetId}`);
        const result = await response.json();
        
        if (result.success) {
            const select = document.getElementById('viz-result');
            select.innerHTML = '<option value="">请选择聚类结果</option>' +
                result.data.map(r => 
                    `<option value="${r.id}">${r.algorithm} (${r.n_clusters}簇)</option>`
                ).join('');
        }
    } catch (error) {
        console.error('加载聚类结果失败:', error);
    }
}

// 加载热点
async function loadHotspots() {
    const resultId = document.getElementById('viz-result').value;
    if (!resultId) return;
    
    try {
        const response = await fetch(`${API_BASE}/clustering-results/${resultId}/hotspots`);
        const result = await response.json();
        
        if (result.success) {
            currentHotspots = result.data;
            displayHotspotsOnMap(result.data);
            updateCharts(result.data);
        }
    } catch (error) {
        console.error('加载热点失败:', error);
    }
}

// 初始化地图
function initMap() {
    // 使用百度地图API（需要替换为实际的AK）
    map = new BMap.Map("map-container");
    map.centerAndZoom(new BMap.Point(116.404, 39.915), 11);
    map.enableScrollWheelZoom(true);
}

// 在地图上显示热点
function displayHotspotsOnMap(hotspots) {
    if (!map) return;
    
    map.clearOverlays();
    
    hotspots.forEach((hotspot, index) => {
        const point = new BMap.Point(hotspot.center_lon, hotspot.center_lat);
        const marker = new BMap.Marker(point);
        
        const infoWindow = new BMap.InfoWindow(`
            <div style="padding: 10px;">
                <h4>热点 ${hotspot.cluster_id}</h4>
                <p>位置: (${hotspot.center_lat.toFixed(6)}, ${hotspot.center_lon.toFixed(6)})</p>
                <p>点数: ${hotspot.num_points}</p>
                <p>半径: ${hotspot.radius ? hotspot.radius.toFixed(4) : 'N/A'}</p>
            </div>
        `);
        
        marker.addEventListener("click", function() {
            map.openInfoWindow(infoWindow, point);
        });
        
        map.addOverlay(marker);
        
        // 添加圆形覆盖物表示半径
        if (hotspot.radius) {
            const circle = new BMap.Circle(point, hotspot.radius * 111000, {
                strokeColor: "#667eea",
                fillColor: "#667eea",
                fillOpacity: 0.2
            });
            map.addOverlay(circle);
        }
    });
    
    // 如果有热点，调整地图视野
    if (hotspots.length > 0) {
        const points = hotspots.map(h => new BMap.Point(h.center_lon, h.center_lat));
        map.setViewport(points);
    }
}

// 更新图表
function updateCharts(hotspots) {
    // 簇规模分布图
    const clusterSizes = hotspots.map(h => h.num_points);
    updateChart('cluster-size-chart', {
        type: 'bar',
        data: {
            labels: hotspots.map(h => `簇 ${h.cluster_id}`),
            datasets: [{
                label: '点数',
                data: clusterSizes,
                backgroundColor: 'rgba(102, 126, 234, 0.6)'
            }]
        },
        options: {
            responsive: true,
            scales: {
                y: { beginAtZero: true }
            }
        }
    });
    
    // 指标对比图（如果有多个结果）
    // 这里简化处理，实际应该对比多个算法的结果
}

// 更新图表辅助函数
function updateChart(canvasId, config) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    
    if (charts[canvasId]) {
        charts[canvasId].destroy();
    }
    
    charts[canvasId] = new Chart(canvas, config);
}

// ========== 对比报告 ==========

// 加载数据集到报告下拉框
async function loadDatasetsForReport() {
    try {
        const response = await fetch(`${API_BASE}/datasets`);
        const result = await response.json();
        
        if (result.success) {
            const select = document.getElementById('report-dataset');
            select.innerHTML = '<option value="">请选择数据集</option>' +
                result.data.map(ds => 
                    `<option value="${ds.id}">${ds.name}</option>`
                ).join('');
        }
    } catch (error) {
        console.error('加载数据集失败:', error);
    }
}

// 加载对比报告
async function loadComparisonReport() {
    const datasetId = document.getElementById('report-dataset').value;
    if (!datasetId) return;
    
    try {
        const response = await fetch(`${API_BASE}/comparison-report/${datasetId}`);
        const result = await response.json();
        
        if (result.success) {
            displayComparisonReport(result.report);
        }
    } catch (error) {
        showError('加载报告失败: ' + error.message);
    }
}

// 显示对比报告
function displayComparisonReport(report) {
    const container = document.getElementById('comparison-report');
    
    if (report.algorithms.length === 0) {
        container.innerHTML = '<p>该数据集暂无聚类结果</p>';
        return;
    }
    
    const table = `
        <table class="comparison-table">
            <thead>
                <tr>
                    <th>算法</th>
                    <th>簇数</th>
                    <th>噪声比例</th>
                    <th>轮廓系数</th>
                    <th>DBI指标</th>
                    <th>执行时间(秒)</th>
                </tr>
            </thead>
            <tbody>
                ${report.algorithms.map(algo => `
                    <tr>
                        <td>${algo.algorithm}</td>
                        <td>${algo.n_clusters}</td>
                        <td>${(algo.noise_ratio * 100).toFixed(2)}%</td>
                        <td>${algo.silhouette_score !== null ? algo.silhouette_score.toFixed(4) : 'N/A'}</td>
                        <td>${algo.davies_bouldin_score !== null ? algo.davies_bouldin_score.toFixed(4) : 'N/A'}</td>
                        <td>${algo.execution_time.toFixed(2)}</td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
    
    container.innerHTML = table;
}

// 导出报告
async function exportReport(format) {
    const datasetId = document.getElementById('report-dataset').value;
    if (!datasetId) {
        showError('请先选择数据集');
        return;
    }
    
    try {
        const response = await fetch(`${API_BASE}/comparison-report/${datasetId}?format=${format}`);
        
        if (format === 'json') {
            const result = await response.json();
            if (result.success) {
                downloadJSON(result.report, `comparison_report_${datasetId}.json`);
            } else {
                showError('导出失败: ' + result.error);
            }
        } else {
            const blob = await response.blob();
            downloadBlob(blob, `comparison_report_${datasetId}.csv`);
        }
    } catch (error) {
        showError('导出失败: ' + error.message);
    }
}

// ========== 工具函数 ==========

function showError(message) {
    const errorDiv = document.createElement('div');
    errorDiv.className = 'error';
    errorDiv.textContent = message;
    document.body.insertBefore(errorDiv, document.body.firstChild);
    setTimeout(() => errorDiv.remove(), 5000);
}

function showSuccess(message) {
    const successDiv = document.createElement('div');
    successDiv.className = 'success';
    successDiv.textContent = message;
    document.body.insertBefore(successDiv, document.body.firstChild);
    setTimeout(() => successDiv.remove(), 5000);
}

function showLoading(containerId, message) {
    const container = document.getElementById(containerId);
    container.innerHTML = `<div class="loading">${message}</div>`;
}

function downloadJSON(data, filename) {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    downloadBlob(blob, filename);
}

function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
}

