"""
数据导入模块：支持CSV和API导入，数据质检
"""
import pandas as pd
import requests
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from models import Dataset, get_db
from config import UPLOAD_FOLDER


class DataImporter:
    """数据导入器"""
    
    REQUIRED_FIELDS = ["lon", "lat", "timestamp"]  # 必需字段
    OPTIONAL_FIELDS = ["user_id", "speed", "direction"]  # 可选字段
    
    def __init__(self, db: Session):
        self.db = db
    
    def import_from_csv(self, file_path: str, dataset_name: str) -> Dict:
        """
        从CSV文件导入数据
        
        Args:
            file_path: CSV文件路径
            dataset_name: 数据集名称
            
        Returns:
            导入结果字典
        """
        try:
            # 读取CSV
            df = pd.read_csv(file_path)
            
            # 数据质检
            validation_result = self._validate_data(df)
            
            if not validation_result["valid"]:
                return {
                    "success": False,
                    "error": "数据质检失败",
                    "validation": validation_result
                }
            
            # 解析时间字段
            if "timestamp" in df.columns:
                df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
            
            # 计算统计信息
            row_count = len(df)
            time_span_start = df["timestamp"].min() if "timestamp" in df.columns else None
            time_span_end = df["timestamp"].max() if "timestamp" in df.columns else None
            
            # 保存文件到uploads目录
            saved_path = UPLOAD_FOLDER / f"{dataset_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            df.to_csv(saved_path, index=False)
            
            # 保存到数据库
            dataset = Dataset(
                name=dataset_name,
                file_path=str(saved_path),
                source_type="csv",
                row_count=row_count,
                time_span_start=time_span_start,
                time_span_end=time_span_end,
                field_validation=validation_result
            )
            self.db.add(dataset)
            self.db.commit()
            
            return {
                "success": True,
                "dataset_id": dataset.id,
                "row_count": row_count,
                "time_span": {
                    "start": time_span_start.isoformat() if time_span_start else None,
                    "end": time_span_end.isoformat() if time_span_end else None
                },
                "validation": validation_result
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    def import_from_api(self, api_url: str, dataset_name: str, params: Optional[Dict] = None) -> Dict:
        """
        从API导入数据
        
        Args:
            api_url: API端点URL
            dataset_name: 数据集名称
            params: API请求参数
            
        Returns:
            导入结果字典
        """
        try:
            # 调用API
            response = requests.get(api_url, params=params or {}, timeout=30)
            response.raise_for_status()
            
            # 解析JSON数据
            data = response.json()
            if isinstance(data, dict) and "data" in data:
                data = data["data"]
            
            df = pd.DataFrame(data)
            
            # 数据质检
            validation_result = self._validate_data(df)
            
            if not validation_result["valid"]:
                return {
                    "success": False,
                    "error": "数据质检失败",
                    "validation": validation_result
                }
            
            # 解析时间字段
            if "timestamp" in df.columns:
                df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
            
            # 计算统计信息
            row_count = len(df)
            time_span_start = df["timestamp"].min() if "timestamp" in df.columns else None
            time_span_end = df["timestamp"].max() if "timestamp" in df.columns else None
            
            # 保存到文件
            saved_path = UPLOAD_FOLDER / f"{dataset_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            df.to_csv(saved_path, index=False)
            
            # 保存到数据库
            dataset = Dataset(
                name=dataset_name,
                file_path=str(saved_path),
                source_type="api",
                row_count=row_count,
                time_span_start=time_span_start,
                time_span_end=time_span_end,
                field_validation=validation_result
            )
            self.db.add(dataset)
            self.db.commit()
            
            return {
                "success": True,
                "dataset_id": dataset.id,
                "row_count": row_count,
                "time_span": {
                    "start": time_span_start.isoformat() if time_span_start else None,
                    "end": time_span_end.isoformat() if time_span_end else None
                },
                "validation": validation_result
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    def _validate_data(self, df: pd.DataFrame) -> Dict:
        """
        数据质检
        
        Returns:
            质检结果字典
        """
        result = {
            "valid": True,
            "errors": [],
            "warnings": [],
            "field_info": {}
        }
        
        # 检查必需字段
        for field in self.REQUIRED_FIELDS:
            if field not in df.columns:
                result["valid"] = False
                result["errors"].append(f"缺少必需字段: {field}")
            else:
                # 检查空值
                null_count = df[field].isnull().sum()
                if null_count > 0:
                    result["warnings"].append(f"字段 {field} 有 {null_count} 个空值")
                
                # 字段统计信息
                result["field_info"][field] = {
                    "dtype": str(df[field].dtype),
                    "null_count": int(null_count),
                    "unique_count": int(df[field].nunique())
                }
        
        # 检查坐标范围（经纬度合理性）
        if "lon" in df.columns and "lat" in df.columns:
            lon_valid = df["lon"].between(-180, 180).sum()
            lat_valid = df["lat"].between(-90, 90).sum()
            
            if lon_valid < len(df):
                result["warnings"].append(f"经度范围异常: {len(df) - lon_valid} 条记录")
            if lat_valid < len(df):
                result["warnings"].append(f"纬度范围异常: {len(df) - lat_valid} 条记录")
        
        # 检查时间字段
        if "timestamp" in df.columns:
            try:
                pd.to_datetime(df["timestamp"], errors="raise")
            except:
                result["warnings"].append("时间字段格式可能不正确")
        
        return result
    
    def load_dataset(self, dataset_id: int) -> Optional[pd.DataFrame]:
        """从数据库加载数据集"""
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset or not dataset.file_path:
            return None
        
        return pd.read_csv(dataset.file_path)

