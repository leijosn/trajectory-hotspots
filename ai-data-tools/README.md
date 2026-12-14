# 图像数据清洗工具

面向 AI 训练数据的图像入口清洗：分辨率过滤 → 模糊检测 → 感知哈希去重 → 输出保留清单与统计报告，外层用 shell 脚本串起批量执行与日志。

## 目录

```
ai-data-tools/
├── scripts/
│   ├── make_demo_set.py    # 生成 300 张测试集（正常/重复/近似重复/过小/模糊）
│   ├── image_clean.py      # 清洗主逻辑：分辨率 + 模糊 + dHash 去重
│   └── clean_images.sh     # 批量入口：环境校验、规模统计、执行、日志轮转
└── data/
    ├── raw/                # 原始图像
    ├── clean/              # 清洗后保留的图像
    ├── clean_report.csv    # 逐张决策明细
    └── logs/               # 运行日志（保留 7 天）
```

## 运行

```bash
# 1. 生成测试集（可选，用于验证流程）
python3 scripts/make_demo_set.py

# 2. 标定模糊阈值（先看数据分布，再定阈值）
python3 scripts/image_clean.py --src data/raw --dst data/_cal --report data/_cal.csv --calibrate

# 3. 执行清洗
bash scripts/clean_images.sh data/raw data/clean
# 自定义模糊阈值：BLUR_THRESH=60 bash scripts/clean_images.sh data/raw data/clean
```

## 判定规则

| 规则 | 实现 | 默认阈值 |
|---|---|---|
| 过小图 | 最短边 < min-side | 256 px |
| 模糊图 | 灰度拉普拉斯方差 < blur-thresh | 30（测试集标定） |
| 重复图 | dHash 汉明距离 ≤ ham-dist | 6 |
| 损坏文件 | 打开/解码异常 | — |

模糊阈值与数据强相关：脚本提供 `--calibrate` 输出 P1/P5/P10/P25/P50 分数分布，建议取 P5~P10 之间，避免一刀切。

## 测试集上的结果

300 张输入 → 保留 181 张（60.3%）

- 过小 25 张、模糊 25 张、重复 69 张（其中近似重复 29 张）
- 去重率 23.0%，无损坏文件

## 已知限制

- dHash 对旋转、强裁剪敏感，工业场景可换 pHash/CNN 特征
- 模糊检测基于全图方差，对"主体清晰、背景虚化"的人像会误判，需要分区域计算
- 单进程串行，万张级数据建议加多进程或批处理队列
