"""
系统配置文件
"""
import os
from pathlib import Path

# 基础配置
BASE_DIR = Path(__file__).parent
UPLOAD_FOLDER = BASE_DIR / "uploads"
UPLOAD_FOLDER.mkdir(exist_ok=True)

# 数据库配置
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///trajectory_hotspots.db")

# LLM API 配置
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai")  # openai, tongyi, zhipu
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
TONGYI_API_KEY = os.getenv("TONGYI_API_KEY", "")
ZHIPU_API_KEY = os.getenv("ZHIPU_API_KEY", "")

# 聚类算法默认参数
CLUSTERING_CONFIGS = {
    "kmeans": {
        "n_clusters": 5,
        "random_state": 42
    },
    "dbscan": {
        "eps": 0.5,
        "min_samples": 5
    },
    "hdbscan": {
        "min_cluster_size": 5,
        "min_samples": 3
    },
    "st_dbscan": {
        "eps1": 0.5,  # 空间距离阈值
        "eps2": 30,   # 时间距离阈值（秒）
        "min_samples": 5
    }
}

# Flask 配置
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")
MAX_CONTENT_LENGTH = 100 * 1024 * 1024  # 100MB

