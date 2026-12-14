"""
LLM智能建议服务：调用大模型API生成自然语言建议
"""
import json
import requests
from typing import Dict, Optional
from config import (
    LLM_PROVIDER, OPENAI_API_KEY, TONGYI_API_KEY, ZHIPU_API_KEY
)


class LLMService:
    """LLM服务类"""
    
    def __init__(self, provider: str = None):
        self.provider = provider or LLM_PROVIDER
        self.api_key = self._get_api_key()
    
    def _get_api_key(self) -> str:
        """获取API密钥"""
        if self.provider == "openai":
            return OPENAI_API_KEY
        elif self.provider == "tongyi":
            return TONGYI_API_KEY
        elif self.provider == "zhipu":
            return ZHIPU_API_KEY
        return ""
    
    def generate_suggestion(self, clustering_summary: Dict, statistics: Dict) -> Dict:
        """
        生成智能建议
        
        Args:
            clustering_summary: 聚类结果摘要
            statistics: 统计信息
            
        Returns:
            建议结果字典
        """
        if not self.api_key:
            return {
                "success": False,
                "error": f"{self.provider} API密钥未配置"
            }
        
        try:
            if self.provider == "openai":
                return self._call_openai(clustering_summary, statistics)
            elif self.provider == "tongyi":
                return self._call_tongyi(clustering_summary, statistics)
            elif self.provider == "zhipu":
                return self._call_zhipu(clustering_summary, statistics)
            else:
                return {
                    "success": False,
                    "error": f"不支持的LLM提供商: {self.provider}"
                }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    def _call_openai(self, clustering_summary: Dict, statistics: Dict) -> Dict:
        """调用OpenAI API"""
        prompt = self._build_prompt(clustering_summary, statistics)
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        data = {
            "model": "gpt-3.5-turbo",
            "messages": [
                {"role": "system", "content": "你是一个城市交通分析专家，擅长分析轨迹热点数据并提供决策建议。"},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.7,
            "max_tokens": 1000
        }
        
        response = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers=headers,
            json=data,
            timeout=30
        )
        response.raise_for_status()
        
        result = response.json()
        suggestion_text = result["choices"][0]["message"]["content"]
        
        return {
            "success": True,
            "provider": "openai",
            "suggestion_text": suggestion_text,
            "analysis_summary": {
                "clustering_summary": clustering_summary,
                "statistics": statistics
            }
        }
    
    def _call_tongyi(self, clustering_summary: Dict, statistics: Dict) -> Dict:
        """调用通义千问API"""
        prompt = self._build_prompt(clustering_summary, statistics)
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        data = {
            "model": "qwen-turbo",
            "input": {
                "messages": [
                    {"role": "system", "content": "你是一个城市交通分析专家，擅长分析轨迹热点数据并提供决策建议。"},
                    {"role": "user", "content": prompt}
                ]
            },
            "parameters": {
                "temperature": 0.7,
                "max_tokens": 1000
            }
        }
        
        response = requests.post(
            "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation",
            headers=headers,
            json=data,
            timeout=30
        )
        response.raise_for_status()
        
        result = response.json()
        suggestion_text = result["output"]["choices"][0]["message"]["content"]
        
        return {
            "success": True,
            "provider": "tongyi",
            "suggestion_text": suggestion_text,
            "analysis_summary": {
                "clustering_summary": clustering_summary,
                "statistics": statistics
            }
        }
    
    def _call_zhipu(self, clustering_summary: Dict, statistics: Dict) -> Dict:
        """调用智谱AI API"""
        prompt = self._build_prompt(clustering_summary, statistics)
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        data = {
            "model": "glm-4",
            "messages": [
                {"role": "system", "content": "你是一个城市交通分析专家，擅长分析轨迹热点数据并提供决策建议。"},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.7,
            "max_tokens": 1000
        }
        
        response = requests.post(
            "https://open.bigmodel.cn/api/paas/v4/chat/completions",
            headers=headers,
            json=data,
            timeout=30
        )
        response.raise_for_status()
        
        result = response.json()
        suggestion_text = result["choices"][0]["message"]["content"]
        
        return {
            "success": True,
            "provider": "zhipu",
            "suggestion_text": suggestion_text,
            "analysis_summary": {
                "clustering_summary": clustering_summary,
                "statistics": statistics
            }
        }
    
    def _build_prompt(self, clustering_summary: Dict, statistics: Dict) -> str:
        """构建提示词"""
        prompt = f"""请基于以下城市出行轨迹热点分析结果，生成自然语言决策建议：

## 聚类分析结果
- 使用的算法: {clustering_summary.get('algorithm', '未知')}
- 发现的簇数: {clustering_summary.get('n_clusters', 0)}
- 噪声点比例: {clustering_summary.get('noise_ratio', 0):.2%}
- 轮廓系数: {clustering_summary.get('silhouette_score', 'N/A')}
- DBI指标: {clustering_summary.get('davies_bouldin_score', 'N/A')}
- 执行时间: {clustering_summary.get('execution_time', 0):.2f}秒

## 统计信息
{json.dumps(statistics, ensure_ascii=False, indent=2)}

## 热点信息
"""
        
        hotspots = clustering_summary.get('hotspots', [])
        for i, hotspot in enumerate(hotspots[:10], 1):  # 只显示前10个热点
            prompt += f"\n热点{i}: 位置({hotspot.get('center_lat', 0):.6f}, {hotspot.get('center_lon', 0):.6f}), "
            prompt += f"包含{hotspot.get('num_points', 0)}个轨迹点, "
            prompt += f"半径约{hotspot.get('radius', 0):.4f}度\n"
        
        prompt += """
请提供以下方面的建议：
1. 交通调度建议（如增派车次、调整路线）
2. 安防巡检建议（如重点关注区域、异常聚集点）
3. 其他有价值的决策参考

请用简洁明了的语言，控制在200字以内。"""
        
        return prompt

