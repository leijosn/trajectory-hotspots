# 城市出行轨迹热点分析与智能决策系统

用聚类把「出行轨迹点」变成「可解释的热点」：同一套数据、同一套指标，横向评测 K-Means / DBSCAN / HDBSCAN / ST-DBSCAN 四种算法，并针对 ST-DBSCAN 的链式合并缺陷做了两阶段改造。后端 Flask 提供 11 个 REST 接口，前端可视化热点分布与指标对比，可按需调用大模型生成中文调度建议。

## 核心结果（2 万条合成轨迹，43 组参数网格）

| 算法 | 最优参数 | 簇数 | 噪声比例 | 轮廓系数 | DBI（越低越好） | 耗时(s) |
| --- | --- | --- | --- | --- | --- | --- |
| **DBSCAN** | eps=100m, min_samples=20 | 5 | 12.76% | **0.8312** | **0.2507** | 0.159 |
| HDBSCAN | min_cluster_size=100, min_samples=10 | 5 | 4.76% | 0.7846 | 0.2986 | 0.234 |
| K-Means | k=7 | 7 | 0.00% | 0.7479 | 0.5717 | 0.056 |
| ST-DBSCAN（原始实现） | eps1=300m, eps2=2h, min_pts=10 | 8 | 9.38% | 0.2904 | 111.0714 | 10.484 |
| **ST-DBSCAN（两阶段改进）** | eps1=300m, eps2=3h, min_pts=20 | 5 | 6.62% | 0.8005 | **0.2831** | 0.675 |

四个结论：

1. **DBSCAN 是这批数据的最优选型**——准确还原植入的 5 个热点，轮廓 0.83、DBI 0.25，并把 12.76% 的随机游走点判为噪声，与「热点 + 散点」的业务假设一致。
2. **K-Means 会过分割**：轮廓系数从 k=3 的 0.6068 升到 k=7 的 0.7479，而真实热点数是 5（k=5 时轮廓 0.7365、DBI 0.3521）。只用轮廓系数选 k 会偏大，必须结合 DBI 和业务可解释性。
3. **修掉了 ST-DBSCAN 的链式合并缺陷**：时空联合邻域下 A~B、B~C 密度可达但 A、C 时间差已超窗，密度可达沿链传递，时间窗 eps2≥2h 时整条时间轴并成巨簇（簇数在 8～32 间剧烈波动，DBI 111.07）。改为「先空间 DBSCAN 找热点，再在每个热点内按时间切段」的两阶段方案后，DBI 111 → 0.25，耗时 10.48s → 0.68s。
4. **也被否掉的方案**：中途试过「合并时校验簇内时间跨度」，因拒绝合法合并而碎片化（97 个簇、轮廓 -0.25），所以最终走两阶段。

评测口径：5 个高斯热点 + 2000 条均匀噪声，双峰通勤时段，米制投影坐标；轮廓系数抽样 5000 点。全部指标见 `benchmark/benchmark_results.csv`，逐条结论见 `benchmark/benchmark_summary.md`。

## 可视化

![K-Means 的 k 选择](benchmark/fig_kmeans_k.png)
![DBSCAN 噪声比例随 eps 变化](benchmark/fig_dbscan_noise_heatmap.png)
![ST-DBSCAN 改进前后对比](benchmark/fig_st_dbscan_fix.png)

## 系统能力

- **数据接入**：CSV 上传 / API 拉取，字段质检（经纬度范围、时间可解析），入库 SQLite（SQLAlchemy），记录数据规模与质检结果。
- **聚类分析**：K-Means、DBSCAN、HDBSCAN、ST-DBSCAN（含两阶段版本），统一产出簇数、噪声比例、轮廓系数、DBI、耗时。
- **可视化**：热点散点图 / 热力图、簇规模分布、时段热度、算法指标对比（Chart.js + 百度地图 JS API）。
- **报告与导出**：簇指标对比报告，结果导出 CSV / JSON。
- **智能建议**：把聚类摘要与统计结果拼成 Prompt，调用 OpenAI / 通义千问 / 智谱（OpenAI 兼容接口）生成交通调度与安防巡检建议。

## 技术栈

Python 3 · Flask · SQLAlchemy · Pandas · NumPy · scikit-learn · hdbscan · Chart.js · 百度地图 JS API

## 快速开始

```bash
pip install -r requirements.txt
python app.py                      # 默认 http://localhost:5000
```

可选环境变量：

```bash
export DATABASE_URL="sqlite:///trajectory_hotspots.db"
export LLM_PROVIDER="openai"        # openai / tongyi / zhipu
export OPENAI_API_KEY="sk-..."       # 对应 provider 的 key，用不到智能建议可不配
```

前端需要把 `static/index.html` 里的 `YOUR_BAIDU_MAP_AK` 换成自己的百度地图 AK（不影响无地图的图表页）。

复现基准评测：

```bash
python benchmark/eval_benchmark.py
```

## 主要接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET / POST | `/api/datasets` | 数据集列表 / 上传 CSV 导入 |
| POST | `/api/datasets/api` | 从第三方 API 拉取数据导入 |
| GET | `/api/datasets/<id>` | 数据集详情（规模、字段质检） |
| POST | `/api/datasets/<id>/cluster` | 按指定算法与参数跑聚类 |
| GET | `/api/clustering-results` | 聚类结果列表 |
| GET | `/api/clustering-results/<id>/hotspots` | 热点明细 |
| POST | `/api/clustering-results/<id>/suggest` | 生成中文建议（大模型） |
| GET | `/api/comparison-report/<dataset_id>` | 多算法对比报告 |
| GET | `/api/clustering-results/<id>/export` | 导出 CSV / JSON |

共 11 个路由，全部在 `app.py`。

## 项目结构

```
trajectory_hotspots/
├── app.py                 # Flask 主应用（11 个 REST 路由）
├── clustering.py          # 四种聚类实现 + 统一指标（含两阶段 ST-DBSCAN）
├── data_import.py         # CSV / API 导入与字段质检
├── llm_service.py         # OpenAI / 通义 / 智谱 三家调用分支
├── models.py              # 数据集、聚类结果、热点模型
├── benchmark/             # 43 组参数评测脚本、结果 csv、结论稿、图表
├── static/                # index.html + app.js + style.css
└── ai-data-tools/         # 配套的图像清洗小工具（脚本 + 说明）
```

## 已知限制

- 存储用 SQLite，未做空间索引；十万级以上轨迹建议换 PostgreSQL + PostGIS。
- 基准数据是合成数据，没有人工标注真值，因此评估指标是轮廓系数 / DBI / 噪声比例与「是否还原植入的 5 个热点」，**不对外声称准确率**。
- 智能建议依赖第三方大模型 API，未做本地模型部署与结果缓存。
- 地图底图依赖百度地图 AK，需自行申请。

## 说明

个人毕业设计工程（独立完成），按「代码实际实现」整理，论文中未落地的设计（如 PostGIS 空间索引、本地双模型部署、PDF 报告导出）未在此列。
