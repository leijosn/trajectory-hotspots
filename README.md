# 多模型对比的城市出行轨迹热点分析与智能决策辅助系统

## 项目简介

本系统通过对轨迹数据进行聚类分析，找出出行热点、异常聚集点，为交通调度、安防巡检提供决策参考。系统支持多种聚类算法对比，并集成大模型API生成自然语言建议。

## 核心功能

1. **数据接入与管理**
   - 支持CSV文件导入和API数据导入
   - 自动记录数据集规模（行数、时间跨度）
   - 字段质检结果记录
   - 数据入库（SQLite/MySQL）

2. **多模型聚类对比**
   - 支持KMeans、DBSCAN、HDBSCAN、ST-DBSCAN等多种算法
   - 记录簇数、噪声比例、轮廓系数、DBI等指标
   - 支持参数对比和效果评估

3. **可视化界面**
   - Web界面展示热点分布（散点图/热力图）
   - 统计图表（簇规模分布、时间段热度变化、指标对比）
   - 交互式地图展示

4. **模型效果对比报告**
   - 前端页面汇总各模型结果
   - 显示簇数、指标、运行耗时
   - 支持导出CSV/JSON格式

5. **智能建议（大模型API）**
   - 调用LLM（OpenAI/通义千问/智谱AI）
   - 基于聚类摘要和统计结果生成自然语言建议
   - 提供交通调度和安防巡检建议

6. **接口与导出**
   - 热点列表、指标结果支持REST API
   - 支持CSV/JSON格式导出

## 技术栈

- **后端**: Flask, SQLAlchemy
- **数据处理**: Pandas, NumPy
- **聚类算法**: scikit-learn, HDBSCAN
- **前端**: HTML, CSS, JavaScript, Chart.js
- **地图**: 百度地图API（需自行申请AK）

## 安装与运行

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置环境变量（可选）

```bash
# 数据库配置（默认使用SQLite）
export DATABASE_URL="sqlite:///trajectory_hotspots.db"

# LLM API配置（至少配置一个）
export LLM_PROVIDER="openai"  # openai, tongyi, zhipu
export OPENAI_API_KEY="your-openai-api-key"
export TONGYI_API_KEY="your-tongyi-api-key"
export ZHIPU_API_KEY="your-zhipu-api-key"
```

### 3. 初始化数据库

数据库会在首次运行时自动创建。如果需要手动初始化：

```python
from models import init_db
init_db()
```

### 4. 运行应用

```bash
python app.py
```

应用将在 `http://localhost:5000` 启动。

### 5. 访问前端界面

打开浏览器访问 `http://localhost:5000/static/index.html`

**注意**: 如果使用百度地图，需要在 `static/index.html` 中替换 `YOUR_BAIDU_MAP_AK` 为你的百度地图API密钥。

## 数据格式要求

CSV文件或API返回的数据应包含以下字段：

**必需字段**:
- `lon`: 经度（-180到180）
- `lat`: 纬度（-90到90）
- `timestamp`: 时间戳（支持多种时间格式）

**可选字段**:
- `user_id`: 用户ID
- `speed`: 速度
- `direction`: 方向

示例CSV格式：
```csv
lon,lat,timestamp,user_id
116.397128,39.916527,2024-01-01 08:00:00,user001
116.407394,39.904211,2024-01-01 08:05:00,user002
```

## API接口文档

### 数据集管理

- `GET /api/datasets` - 获取数据集列表
- `POST /api/datasets` - 上传CSV文件导入数据
- `POST /api/datasets/api` - 从API导入数据
- `GET /api/datasets/<id>` - 获取数据集详情

### 聚类分析

- `POST /api/datasets/<id>/cluster` - 运行聚类分析
- `GET /api/clustering-results` - 获取聚类结果列表
- `GET /api/clustering-results/<id>/hotspots` - 获取热点列表

### LLM智能建议

- `POST /api/clustering-results/<id>/suggest` - 生成智能建议

### 报告导出

- `GET /api/comparison-report/<dataset_id>` - 获取对比报告
- `GET /api/clustering-results/<id>/export` - 导出聚类结果（CSV/JSON）

## 使用示例

### 1. 导入数据

**CSV导入**:
```bash
curl -X POST http://localhost:5000/api/datasets \
  -F "file=@trajectory_data.csv" \
  -F "name=测试数据集"
```

**API导入**:
```bash
curl -X POST http://localhost:5000/api/datasets/api \
  -H "Content-Type: application/json" \
  -d '{
    "api_url": "https://api.example.com/trajectory",
    "name": "API数据集"
  }'
```

### 2. 运行聚类分析

```bash
curl -X POST http://localhost:5000/api/datasets/1/cluster \
  -H "Content-Type: application/json" \
  -d '{
    "algorithms": ["kmeans", "dbscan"],
    "parameters": {
      "kmeans": {"n_clusters": 5},
      "dbscan": {"eps": 0.5, "min_samples": 5}
    }
  }'
```

### 3. 生成智能建议

```bash
curl -X POST http://localhost:5000/api/clustering-results/1/suggest \
  -H "Content-Type: application/json" \
  -d '{
    "provider": "openai"
  }'
```

## 项目结构

```
trajectory_hotspots/
├── app.py                 # Flask主应用
├── models.py              # 数据库模型
├── config.py              # 配置文件
├── data_import.py         # 数据导入模块
├── clustering.py          # 聚类分析模块
├── llm_service.py         # LLM服务模块
├── requirements.txt       # 依赖列表
├── README.md             # 项目说明
├── static/               # 前端静态文件
│   ├── index.html       # 主页面
│   ├── style.css        # 样式文件
│   └── app.js           # 前端逻辑
└── uploads/              # 上传文件目录（自动创建）
```

## 注意事项

1. **HDBSCAN安装**: 如果遇到HDBSCAN安装问题，可能需要先安装Visual C++ Build Tools（Windows）或相应的编译工具。

2. **地图API**: 百度地图API需要申请密钥，替换 `static/index.html` 中的 `YOUR_BAIDU_MAP_AK`。

3. **LLM API**: 至少需要配置一个LLM API密钥才能使用智能建议功能。

4. **数据量**: 对于大规模数据（>10万条），建议使用MySQL数据库而非SQLite。

5. **性能优化**: ST-DBSCAN算法对时空数据的处理可能需要较长时间，建议先用小数据集测试。

## 许可证

本项目仅供学习和研究使用。

## 联系方式

如有问题或建议，欢迎提交Issue。

