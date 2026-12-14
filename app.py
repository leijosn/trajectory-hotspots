"""
Flask主应用：提供REST API接口
"""
import os
import json
import csv
import io
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from werkzeug.utils import secure_filename
from contextlib import contextmanager

from models import Dataset, ClusteringResult, Hotspot, LLMSuggestion, init_db, SessionLocal
from data_import import DataImporter
from clustering import ClusteringAnalyzer
from llm_service import LLMService
from config import UPLOAD_FOLDER, MAX_CONTENT_LENGTH


def create_app() -> Flask:
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH
    CORS(app)
    
    # 初始化数据库
    init_db()
    
    @contextmanager
    def get_db_session():
        """获取数据库会话的上下文管理器"""
        db = SessionLocal()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    
    @app.route("/api/health", methods=["GET"])
    def health_check():
        """健康检查"""
        return jsonify({"status": "ok", "message": "服务运行正常"})
    
    # ========== 数据导入接口 ==========
    
    @app.route("/api/datasets", methods=["GET"])
    def list_datasets():
        """获取数据集列表"""
        try:
            with get_db_session() as db:
                datasets = db.query(Dataset).order_by(Dataset.created_at.desc()).all()
                result = []
                for ds in datasets:
                    result.append({
                        "id": ds.id,
                        "name": ds.name,
                        "source_type": ds.source_type,
                        "row_count": ds.row_count,
                        "time_span": {
                            "start": ds.time_span_start.isoformat() if ds.time_span_start else None,
                            "end": ds.time_span_end.isoformat() if ds.time_span_end else None
                        },
                        "field_validation": ds.field_validation,
                        "created_at": ds.created_at.isoformat() if ds.created_at else None
                    })
                return jsonify({"success": True, "data": result})
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500
    
    @app.route("/api/datasets", methods=["POST"])
    def import_dataset():
        """导入数据集（CSV文件）"""
        try:
            if 'file' not in request.files:
                return jsonify({"success": False, "error": "未上传文件"}), 400
            
            file = request.files['file']
            dataset_name = request.form.get('name', file.filename or 'unnamed_dataset')
            
            if file.filename == '':
                return jsonify({"success": False, "error": "文件名为空"}), 400
            
            # 保存临时文件
            filename = secure_filename(file.filename)
            temp_path = os.path.join(UPLOAD_FOLDER, f"temp_{filename}")
            file.save(temp_path)
            
            # 导入数据
            with get_db_session() as db:
                importer = DataImporter(db)
                result = importer.import_from_csv(temp_path, dataset_name)
                
                # 删除临时文件
                if os.path.exists(temp_path):
                    os.remove(temp_path)
                
                if result["success"]:
                    return jsonify(result), 201
                else:
                    return jsonify(result), 400
                    
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500
    
    @app.route("/api/datasets/api", methods=["POST"])
    def import_from_api():
        """从API导入数据集"""
        try:
            data = request.get_json()
            api_url = data.get('api_url')
            dataset_name = data.get('name', 'api_dataset')
            params = data.get('params', {})
            
            if not api_url:
                return jsonify({"success": False, "error": "缺少api_url参数"}), 400
            
            with get_db_session() as db:
                importer = DataImporter(db)
                result = importer.import_from_api(api_url, dataset_name, params)
                
                if result["success"]:
                    return jsonify(result), 201
                else:
                    return jsonify(result), 400
                    
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500
    
    @app.route("/api/datasets/<int:dataset_id>", methods=["GET"])
    def get_dataset(dataset_id):
        """获取数据集详情"""
        try:
            with get_db_session() as db:
                dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
                if not dataset:
                    return jsonify({"success": False, "error": "数据集不存在"}), 404
                
                return jsonify({
                    "success": True,
                    "data": {
                        "id": dataset.id,
                        "name": dataset.name,
                        "source_type": dataset.source_type,
                        "row_count": dataset.row_count,
                        "time_span": {
                            "start": dataset.time_span_start.isoformat() if dataset.time_span_start else None,
                            "end": dataset.time_span_end.isoformat() if dataset.time_span_end else None
                        },
                        "field_validation": dataset.field_validation,
                        "created_at": dataset.created_at.isoformat() if dataset.created_at else None
                    }
                })
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500
    
    # ========== 聚类分析接口 ==========
    
    @app.route("/api/datasets/<int:dataset_id>/cluster", methods=["POST"])
    def run_clustering(dataset_id):
        """运行聚类分析"""
        try:
            data = request.get_json() or {}
            algorithms = data.get('algorithms', ['kmeans', 'dbscan'])
            params = data.get('parameters', {})
            
            with get_db_session() as db:
                # 加载数据集
                importer = DataImporter(db)
                df = importer.load_dataset(dataset_id)
                
                if df is None:
                    return jsonify({"success": False, "error": "数据集不存在或无法加载"}), 404
                
                # 运行聚类分析
                analyzer = ClusteringAnalyzer(db)
                results = analyzer.compare_algorithms(df, algorithms=algorithms, **params)
                
                # 保存结果
                saved_results = {}
                for algo, result in results.items():
                    if "error" not in result:
                        result_id = analyzer.save_result(dataset_id, result)
                        saved_results[algo] = {
                            **result,
                            "result_id": result_id
                        }
                    else:
                        saved_results[algo] = result
                
                return jsonify({
                    "success": True,
                    "dataset_id": dataset_id,
                    "results": saved_results
                })
                
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500
    
    @app.route("/api/clustering-results", methods=["GET"])
    def list_clustering_results():
        """获取聚类结果列表"""
        try:
            dataset_id = request.args.get('dataset_id', type=int)
            
            with get_db_session() as db:
                query = db.query(ClusteringResult)
                if dataset_id:
                    query = query.filter(ClusteringResult.dataset_id == dataset_id)
                
                results = query.order_by(ClusteringResult.created_at.desc()).all()
                
                result_list = []
                for r in results:
                    result_list.append({
                        "id": r.id,
                        "dataset_id": r.dataset_id,
                        "algorithm": r.algorithm,
                        "parameters": r.parameters,
                        "n_clusters": r.n_clusters,
                        "noise_ratio": r.noise_ratio,
                        "silhouette_score": r.silhouette_score,
                        "davies_bouldin_score": r.davies_bouldin_score,
                        "execution_time": r.execution_time,
                        "created_at": r.created_at.isoformat() if r.created_at else None
                    })
                
                return jsonify({"success": True, "data": result_list})
                
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500
    
    @app.route("/api/clustering-results/<int:result_id>/hotspots", methods=["GET"])
    def get_hotspots(result_id):
        """获取热点列表"""
        try:
            with get_db_session() as db:
                hotspots = db.query(Hotspot).filter(
                    Hotspot.clustering_result_id == result_id
                ).all()
                
                hotspot_list = []
                for h in hotspots:
                    hotspot_list.append({
                        "id": h.id,
                        "cluster_id": h.cluster_id,
                        "center_lon": h.center_lon,
                        "center_lat": h.center_lat,
                        "num_points": h.num_points,
                        "radius": h.radius,
                        "time_window": h.time_window
                    })
                
                return jsonify({"success": True, "data": hotspot_list})
                
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500
    
    # ========== LLM智能建议接口 ==========
    
    @app.route("/api/clustering-results/<int:result_id>/suggest", methods=["POST"])
    def generate_suggestion(result_id):
        """生成LLM智能建议"""
        try:
            data = request.get_json() or {}
            provider = data.get('provider', 'openai')
            
            with get_db_session() as db:
                # 获取聚类结果
                result = db.query(ClusteringResult).filter(
                    ClusteringResult.id == result_id
                ).first()
                
                if not result:
                    return jsonify({"success": False, "error": "聚类结果不存在"}), 404
                
                # 获取热点
                hotspots = db.query(Hotspot).filter(
                    Hotspot.clustering_result_id == result_id
                ).all()
                
                # 构建摘要
                clustering_summary = {
                    "algorithm": result.algorithm,
                    "n_clusters": result.n_clusters,
                    "noise_ratio": result.noise_ratio,
                    "silhouette_score": result.silhouette_score,
                    "davies_bouldin_score": result.davies_bouldin_score,
                    "execution_time": result.execution_time,
                    "hotspots": [
                        {
                            "cluster_id": h.cluster_id,
                            "center_lon": h.center_lon,
                            "center_lat": h.center_lat,
                            "num_points": h.num_points,
                            "radius": h.radius
                        }
                        for h in hotspots
                    ]
                }
                
                # 获取数据集统计信息
                dataset = db.query(Dataset).filter(Dataset.id == result.dataset_id).first()
                statistics = {
                    "row_count": dataset.row_count if dataset else 0,
                    "time_span": {
                        "start": dataset.time_span_start.isoformat() if dataset and dataset.time_span_start else None,
                        "end": dataset.time_span_end.isoformat() if dataset and dataset.time_span_end else None
                    }
                }
                
                # 调用LLM服务
                llm_service = LLMService(provider=provider)
                suggestion_result = llm_service.generate_suggestion(clustering_summary, statistics)
                
                if suggestion_result["success"]:
                    # 保存建议
                    llm_suggestion = LLMSuggestion(
                        clustering_result_id=result_id,
                        provider=provider,
                        suggestion_text=suggestion_result["suggestion_text"],
                        analysis_summary=suggestion_result["analysis_summary"]
                    )
                    db.add(llm_suggestion)
                    db.commit()
                    
                    return jsonify({
                        "success": True,
                        "suggestion": suggestion_result["suggestion_text"],
                        "provider": suggestion_result.get("provider", provider)
                    })
                else:
                    return jsonify(suggestion_result), 400
                    
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500
    
    # ========== 导出接口 ==========
    
    @app.route("/api/clustering-results/<int:result_id>/export", methods=["GET"])
    def export_result(result_id):
        """导出聚类结果为CSV"""
        try:
            format_type = request.args.get('format', 'csv')  # csv 或 json
            
            with get_db_session() as db:
                result = db.query(ClusteringResult).filter(
                    ClusteringResult.id == result_id
                ).first()
                
                if not result:
                    return jsonify({"success": False, "error": "聚类结果不存在"}), 404
                
                hotspots = db.query(Hotspot).filter(
                    Hotspot.clustering_result_id == result_id
                ).all()
                
                if format_type == 'json':
                    data = {
                        "result_id": result.id,
                        "algorithm": result.algorithm,
                        "parameters": result.parameters,
                        "n_clusters": result.n_clusters,
                        "noise_ratio": result.noise_ratio,
                        "silhouette_score": result.silhouette_score,
                        "davies_bouldin_score": result.davies_bouldin_score,
                        "execution_time": result.execution_time,
                        "hotspots": [
                            {
                                "cluster_id": h.cluster_id,
                                "center_lon": h.center_lon,
                                "center_lat": h.center_lat,
                                "num_points": h.num_points,
                                "radius": h.radius
                            }
                            for h in hotspots
                        ]
                    }
                    return jsonify(data)
                else:  # csv
                    output = io.StringIO()
                    writer = csv.writer(output)
                    
                    # 写入结果信息
                    writer.writerow(["字段", "值"])
                    writer.writerow(["算法", result.algorithm])
                    writer.writerow(["簇数", result.n_clusters])
                    writer.writerow(["噪声比例", result.noise_ratio])
                    writer.writerow(["轮廓系数", result.silhouette_score])
                    writer.writerow(["DBI指标", result.davies_bouldin_score])
                    writer.writerow(["执行时间(秒)", result.execution_time])
                    writer.writerow([])
                    
                    # 写入热点信息
                    writer.writerow(["热点ID", "簇ID", "中心经度", "中心纬度", "点数", "半径"])
                    for h in hotspots:
                        writer.writerow([
                            h.id, h.cluster_id, h.center_lon, h.center_lat,
                            h.num_points, h.radius
                        ])
                    
                    output.seek(0)
                    return send_file(
                        io.BytesIO(output.getvalue().encode('utf-8-sig')),
                        mimetype='text/csv',
                        as_attachment=True,
                        download_name=f'clustering_result_{result_id}.csv'
                    )
                    
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500
    
    @app.route("/api/comparison-report/<int:dataset_id>", methods=["GET"])
    def get_comparison_report(dataset_id):
        """获取模型对比报告"""
        try:
            format_type = request.args.get('format', 'json')
            
            with get_db_session() as db:
                results = db.query(ClusteringResult).filter(
                    ClusteringResult.dataset_id == dataset_id
                ).all()
                
                report = {
                    "dataset_id": dataset_id,
                    "algorithms": []
                }
                
                for r in results:
                    report["algorithms"].append({
                        "algorithm": r.algorithm,
                        "parameters": r.parameters,
                        "n_clusters": r.n_clusters,
                        "noise_ratio": r.noise_ratio,
                        "silhouette_score": r.silhouette_score,
                        "davies_bouldin_score": r.davies_bouldin_score,
                        "execution_time": r.execution_time,
                        "result_id": r.id
                    })
                
                if format_type == 'csv':
                    output = io.StringIO()
                    writer = csv.writer(output)
                    
                    writer.writerow(["算法", "簇数", "噪声比例", "轮廓系数", "DBI指标", "执行时间(秒)"])
                    for algo in report["algorithms"]:
                        writer.writerow([
                            algo["algorithm"],
                            algo["n_clusters"],
                            algo["noise_ratio"],
                            algo["silhouette_score"] if algo["silhouette_score"] is not None else "N/A",
                            algo["davies_bouldin_score"] if algo["davies_bouldin_score"] is not None else "N/A",
                            algo["execution_time"]
                        ])
                    
                    output.seek(0)
                    return send_file(
                        io.BytesIO(output.getvalue().encode('utf-8-sig')),
                        mimetype='text/csv',
                        as_attachment=True,
                        download_name=f'comparison_report_{dataset_id}.csv'
                    )
                else:
                    return jsonify({"success": True, "report": report})
                
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500
    
    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="0.0.0.0", port=5000, debug=True)
