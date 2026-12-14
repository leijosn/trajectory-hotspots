"""
数据库模型定义
"""
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from config import DATABASE_URL

Base = declarative_base()


class Dataset(Base):
    """轨迹数据集表"""
    __tablename__ = "datasets"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False)
    file_path = Column(String(500))
    source_type = Column(String(50))  # csv, api
    row_count = Column(Integer)
    time_span_start = Column(DateTime)
    time_span_end = Column(DateTime)
    field_validation = Column(JSON)  # 字段质检结果
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class ClusteringResult(Base):
    """聚类结果表"""
    __tablename__ = "clustering_results"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, nullable=False)
    algorithm = Column(String(50), nullable=False)  # kmeans, dbscan, hdbscan, st_dbscan
    parameters = Column(JSON)  # 算法参数
    n_clusters = Column(Integer)  # 簇数
    noise_ratio = Column(Float)  # 噪声比例
    silhouette_score = Column(Float)  # 轮廓系数
    davies_bouldin_score = Column(Float)  # DBI指标
    execution_time = Column(Float)  # 执行时间（秒）
    created_at = Column(DateTime, default=datetime.now)


class Hotspot(Base):
    """热点表"""
    __tablename__ = "hotspots"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    clustering_result_id = Column(Integer, nullable=False)
    cluster_id = Column(Integer)  # -1表示噪声点
    center_lon = Column(Float, nullable=False)
    center_lat = Column(Float, nullable=False)
    num_points = Column(Integer)
    radius = Column(Float)  # 半径（可选）
    time_window = Column(String(50))  # 时间窗口


class LLMSuggestion(Base):
    """LLM智能建议表"""
    __tablename__ = "llm_suggestions"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    clustering_result_id = Column(Integer, nullable=False)
    provider = Column(String(50))  # openai, tongyi, zhipu
    suggestion_text = Column(Text)
    analysis_summary = Column(JSON)  # 分析摘要
    created_at = Column(DateTime, default=datetime.now)


# 数据库初始化
engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine)


def init_db():
    """初始化数据库表"""
    Base.metadata.create_all(engine)


def get_db():
    """获取数据库会话"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

