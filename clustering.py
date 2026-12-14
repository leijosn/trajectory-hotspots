"""
多模型聚类对比模块：支持KMeans、DBSCAN、HDBSCAN、ST-DBSCAN
"""
import time
import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional
from sklearn.cluster import KMeans, DBSCAN
from sklearn.metrics import silhouette_score, davies_bouldin_score
try:
    import hdbscan
    HDBSCAN_AVAILABLE = True
except ImportError:
    HDBSCAN_AVAILABLE = False

from models import ClusteringResult, Hotspot
from config import CLUSTERING_CONFIGS


class ClusteringAnalyzer:
    """聚类分析器"""
    
    def __init__(self, db_session):
        self.db = db_session
    
    def run_kmeans(self, df: pd.DataFrame, n_clusters: int = None, random_state: int = 42) -> Dict:
        """运行KMeans聚类"""
        if n_clusters is None:
            n_clusters = CLUSTERING_CONFIGS["kmeans"]["n_clusters"]
        
        start_time = time.time()
        coords = df[["lon", "lat"]].values
        
        kmeans = KMeans(n_clusters=n_clusters, random_state=random_state, n_init=10)
        labels = kmeans.fit_predict(coords)
        
        execution_time = time.time() - start_time
        
        # 计算指标
        n_clusters_found = len(set(labels)) - (1 if -1 in labels else 0)
        noise_ratio = 0.0  # KMeans没有噪声点
        
        # 计算轮廓系数和DBI
        if n_clusters_found > 1:
            silhouette = silhouette_score(coords, labels)
            dbi = davies_bouldin_score(coords, labels)
        else:
            silhouette = None
            dbi = None
        
        # 提取热点
        hotspots = self._extract_hotspots_kmeans(df, labels, kmeans.cluster_centers_)
        
        return {
            "algorithm": "kmeans",
            "parameters": {"n_clusters": n_clusters, "random_state": random_state},
            "labels": labels.tolist(),
            "n_clusters": n_clusters_found,
            "noise_ratio": noise_ratio,
            "silhouette_score": float(silhouette) if silhouette is not None else None,
            "davies_bouldin_score": float(dbi) if dbi is not None else None,
            "execution_time": execution_time,
            "hotspots": hotspots
        }
    
    def run_dbscan(self, df: pd.DataFrame, eps: float = None, min_samples: int = None) -> Dict:
        """运行DBSCAN聚类"""
        if eps is None:
            eps = CLUSTERING_CONFIGS["dbscan"]["eps"]
        if min_samples is None:
            min_samples = CLUSTERING_CONFIGS["dbscan"]["min_samples"]
        
        start_time = time.time()
        coords = df[["lon", "lat"]].values
        
        dbscan = DBSCAN(eps=eps, min_samples=min_samples)
        labels = dbscan.fit_predict(coords)
        
        execution_time = time.time() - start_time
        
        # 计算指标
        n_clusters_found = len(set(labels)) - (1 if -1 in labels else 0)
        noise_count = list(labels).count(-1)
        noise_ratio = noise_count / len(labels) if len(labels) > 0 else 0.0
        
        # 计算轮廓系数和DBI（排除噪声点）
        if n_clusters_found > 1:
            mask = labels != -1
            if mask.sum() > 1:
                silhouette = silhouette_score(coords[mask], labels[mask])
                dbi = davies_bouldin_score(coords[mask], labels[mask])
            else:
                silhouette = None
                dbi = None
        else:
            silhouette = None
            dbi = None
        
        # 提取热点
        hotspots = self._extract_hotspots_dbscan(df, labels)
        
        return {
            "algorithm": "dbscan",
            "parameters": {"eps": eps, "min_samples": min_samples},
            "labels": labels.tolist(),
            "n_clusters": n_clusters_found,
            "noise_ratio": noise_ratio,
            "silhouette_score": float(silhouette) if silhouette is not None else None,
            "davies_bouldin_score": float(dbi) if dbi is not None else None,
            "execution_time": execution_time,
            "hotspots": hotspots
        }
    
    def run_hdbscan(self, df: pd.DataFrame, min_cluster_size: int = None, min_samples: int = None) -> Dict:
        """运行HDBSCAN聚类"""
        if not HDBSCAN_AVAILABLE:
            return {
                "algorithm": "hdbscan",
                "error": "HDBSCAN库未安装，请运行: pip install hdbscan"
            }
        
        if min_cluster_size is None:
            min_cluster_size = CLUSTERING_CONFIGS["hdbscan"]["min_cluster_size"]
        if min_samples is None:
            min_samples = CLUSTERING_CONFIGS["hdbscan"]["min_samples"]
        
        start_time = time.time()
        coords = df[["lon", "lat"]].values
        
        clusterer = hdbscan.HDBSCAN(min_cluster_size=min_cluster_size, min_samples=min_samples)
        labels = clusterer.fit_predict(coords)
        
        execution_time = time.time() - start_time
        
        # 计算指标
        n_clusters_found = len(set(labels)) - (1 if -1 in labels else 0)
        noise_count = list(labels).count(-1)
        noise_ratio = noise_count / len(labels) if len(labels) > 0 else 0.0
        
        # 计算轮廓系数和DBI（排除噪声点）
        if n_clusters_found > 1:
            mask = labels != -1
            if mask.sum() > 1:
                silhouette = silhouette_score(coords[mask], labels[mask])
                dbi = davies_bouldin_score(coords[mask], labels[mask])
            else:
                silhouette = None
                dbi = None
        else:
            silhouette = None
            dbi = None
        
        # 提取热点
        hotspots = self._extract_hotspots_dbscan(df, labels)
        
        return {
            "algorithm": "hdbscan",
            "parameters": {"min_cluster_size": min_cluster_size, "min_samples": min_samples},
            "labels": labels.tolist(),
            "n_clusters": n_clusters_found,
            "noise_ratio": noise_ratio,
            "silhouette_score": float(silhouette) if silhouette is not None else None,
            "davies_bouldin_score": float(dbi) if dbi is not None else None,
            "execution_time": execution_time,
            "hotspots": hotspots
        }
    
    def run_st_dbscan(self, df: pd.DataFrame, eps1: float = None, eps2: float = None, min_samples: int = None) -> Dict:
        """运行ST-DBSCAN聚类（时空DBSCAN）"""
        if eps1 is None:
            eps1 = CLUSTERING_CONFIGS["st_dbscan"]["eps1"]
        if eps2 is None:
            eps2 = CLUSTERING_CONFIGS["st_dbscan"]["eps2"]
        if min_samples is None:
            min_samples = CLUSTERING_CONFIGS["st_dbscan"]["min_samples"]
        
        start_time = time.time()
        
        # 准备时空数据
        coords = df[["lon", "lat"]].values
        
        # 标准化时间（转换为秒数）
        if "timestamp" in df.columns:
            df_time = df.copy()
            df_time["timestamp"] = pd.to_datetime(df_time["timestamp"])
            time_seconds = (df_time["timestamp"] - df_time["timestamp"].min()).dt.total_seconds().values
        else:
            # 如果没有时间字段，使用索引作为时间
            time_seconds = np.arange(len(df))
        
        # 标准化空间和时间维度
        coords_normalized = coords.copy()
        time_normalized = time_seconds.copy()
        
        # 归一化空间坐标（使用eps1作为参考）
        coords_normalized = coords_normalized / eps1
        
        # 归一化时间（使用eps2作为参考）
        if time_normalized.max() > 0:
            time_normalized = time_normalized / eps2
        
        # 合并空间和时间特征
        st_features = np.column_stack([coords_normalized, time_normalized])
        
        # 使用DBSCAN，eps=1（因为已经归一化）
        dbscan = DBSCAN(eps=1.0, min_samples=min_samples)
        labels = dbscan.fit_predict(st_features)
        
        execution_time = time.time() - start_time
        
        # 计算指标
        n_clusters_found = len(set(labels)) - (1 if -1 in labels else 0)
        noise_count = list(labels).count(-1)
        noise_ratio = noise_count / len(labels) if len(labels) > 0 else 0.0
        
        # 计算轮廓系数和DBI（排除噪声点）
        if n_clusters_found > 1:
            mask = labels != -1
            if mask.sum() > 1:
                silhouette = silhouette_score(st_features[mask], labels[mask])
                dbi = davies_bouldin_score(st_features[mask], labels[mask])
            else:
                silhouette = None
                dbi = None
        else:
            silhouette = None
            dbi = None
        
        # 提取热点
        hotspots = self._extract_hotspots_dbscan(df, labels)
        
        return {
            "algorithm": "st_dbscan",
            "parameters": {"eps1": eps1, "eps2": eps2, "min_samples": min_samples},
            "labels": labels.tolist(),
            "n_clusters": n_clusters_found,
            "noise_ratio": noise_ratio,
            "silhouette_score": float(silhouette) if silhouette is not None else None,
            "davies_bouldin_score": float(dbi) if dbi is not None else None,
            "execution_time": execution_time,
            "hotspots": hotspots
        }
    
    def compare_algorithms(self, df: pd.DataFrame, algorithms: List[str] = None, **kwargs) -> Dict:
        """
        对比多种聚类算法
        
        Args:
            df: 数据DataFrame
            algorithms: 要运行的算法列表，默认运行所有
            **kwargs: 各算法的参数
        
        Returns:
            对比结果字典
        """
        if algorithms is None:
            algorithms = ["kmeans", "dbscan"]
            if HDBSCAN_AVAILABLE:
                algorithms.append("hdbscan")
            algorithms.append("st_dbscan")
        
        results = {}
        
        for algo in algorithms:
            try:
                if algo == "kmeans":
                    result = self.run_kmeans(df, **kwargs.get("kmeans", {}))
                elif algo == "dbscan":
                    result = self.run_dbscan(df, **kwargs.get("dbscan", {}))
                elif algo == "hdbscan":
                    result = self.run_hdbscan(df, **kwargs.get("hdbscan", {}))
                elif algo == "st_dbscan":
                    result = self.run_st_dbscan(df, **kwargs.get("st_dbscan", {}))
                else:
                    continue
                
                results[algo] = result
            except Exception as e:
                results[algo] = {"error": str(e)}
        
        return results
    
    def _extract_hotspots_kmeans(self, df: pd.DataFrame, labels: np.ndarray, centers: np.ndarray) -> List[Dict]:
        """从KMeans结果提取热点"""
        hotspots = []
        for cluster_id, center in enumerate(centers):
            mask = labels == cluster_id
            cluster_points = df[mask]
            
            if len(cluster_points) > 0:
                # 计算半径（到中心点的最大距离）
                distances = np.sqrt(
                    (cluster_points["lon"] - center[0])**2 + 
                    (cluster_points["lat"] - center[1])**2
                )
                radius = distances.max() if len(distances) > 0 else 0.0
                
                hotspots.append({
                    "cluster_id": int(cluster_id),
                    "center_lon": float(center[0]),
                    "center_lat": float(center[1]),
                    "num_points": int(len(cluster_points)),
                    "radius": float(radius)
                })
        
        return hotspots
    
    def _extract_hotspots_dbscan(self, df: pd.DataFrame, labels: np.ndarray) -> List[Dict]:
        """从DBSCAN/HDBSCAN结果提取热点"""
        hotspots = []
        unique_labels = set(labels)
        
        for cluster_id in unique_labels:
            if cluster_id == -1:  # 跳过噪声点
                continue
            
            mask = labels == cluster_id
            cluster_points = df[mask]
            
            if len(cluster_points) > 0:
                # 计算中心点（均值）
                center_lon = cluster_points["lon"].mean()
                center_lat = cluster_points["lat"].mean()
                
                # 计算半径（到中心点的最大距离）
                distances = np.sqrt(
                    (cluster_points["lon"] - center_lon)**2 + 
                    (cluster_points["lat"] - center_lat)**2
                )
                radius = distances.max() if len(distances) > 0 else 0.0
                
                hotspots.append({
                    "cluster_id": int(cluster_id),
                    "center_lon": float(center_lon),
                    "center_lat": float(center_lat),
                    "num_points": int(len(cluster_points)),
                    "radius": float(radius)
                })
        
        return hotspots
    
    def save_result(self, dataset_id: int, result: Dict) -> int:
        """保存聚类结果到数据库"""
        clustering_result = ClusteringResult(
            dataset_id=dataset_id,
            algorithm=result["algorithm"],
            parameters=result.get("parameters", {}),
            n_clusters=result.get("n_clusters"),
            noise_ratio=result.get("noise_ratio"),
            silhouette_score=result.get("silhouette_score"),
            davies_bouldin_score=result.get("davies_bouldin_score"),
            execution_time=result.get("execution_time")
        )
        self.db.add(clustering_result)
        self.db.commit()
        self.db.refresh(clustering_result)
        
        # 保存热点
        for hotspot_data in result.get("hotspots", []):
            hotspot = Hotspot(
                clustering_result_id=clustering_result.id,
                cluster_id=hotspot_data["cluster_id"],
                center_lon=hotspot_data["center_lon"],
                center_lat=hotspot_data["center_lat"],
                num_points=hotspot_data["num_points"],
                radius=hotspot_data.get("radius")
            )
            self.db.add(hotspot)
        
        self.db.commit()
        return clustering_result.id

