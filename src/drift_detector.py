"""DRG 分组漂移检测模块

检测医生预期分组与实际分组之间的漂移：
- 漂移类型分类（严重/显著/轻微/无）
- 权重差异计算
- 风险等级评估（高/中/低）
- 漂移汇总报告生成
"""
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List


@dataclass
class DriftResult:
    """漂移检测结果"""
    has_drift: bool  # 是否存在漂移
    drift_type: str  # 漂移类型: 严重漂移/显著漂移/轻微漂移/无漂移
    weight_diff: float  # 权重差异
    risk_level: str  # 风险等级: 高/中/低
    expected_drg: str  # 预期 DRG 代码
    actual_drg: str  # 实际 DRG 代码
    expected_weight: float  # 预期权重
    actual_weight: float  # 实际权重
    explanation: str  # 漂移说明
    recommendations: List[str]  # 建议列表


class DriftDetector:
    """DRG 分组漂移检测器

    检测预期分组与实际分组之间的漂移情况。
    漂移类型定义：
    - 严重漂移：DRG 代码完全不同（可能为编码错误或漏填）
    - 显著漂移：DRG 代码相同但权重差异 > 0.5
    - 轻微漂移：权重差异在 0.2-0.5 之间
    - 无漂移：权重差异 < 0.2

    风险等级定义：
    - 高：严重漂移 或 显著漂移（权重差 > 0.5）
    - 中：轻微漂移（权重差 0.2-0.5）
    - 低：权重差 < 0.2
    """

    def __init__(self, drg_engine=None):
        """初始化漂移检测器

        Args:
            drg_engine: DRG 规则引擎实例（用于查询权重），可选
        """
        self.drg_engine = drg_engine
        self._drift_history: List[DriftResult] = []

    def detect_drift(
        self,
        expected_drg: str,
        actual_drg: str,
        case_info: Optional[Dict[str, Any]] = None
    ) -> DriftResult:
        """检测分组漂移

        Args:
            expected_drg: 医生预期 DRG 代码
            actual_drg: 实际分组 DRG 代码
            case_info: 病例信息（可选，用于生成建议）

        Returns:
            DriftResult: 漂移检测结果
        """
        # 计算权重差异
        weight_diff = self._calculate_weight_diff(expected_drg, actual_drg)

        # 获取各自权重
        expected_weight = self._get_drg_weight(expected_drg)
        actual_weight = self._get_drg_weight(actual_drg)

        # 分类漂移类型
        drift_type = self._classify_drift_type(expected_drg, actual_drg, weight_diff)

        # 分配风险等级
        risk_level = self._assign_risk_level(drift_type, weight_diff)

        # 生成漂移说明
        explanation = self._generate_explanation(
            expected_drg, actual_drg, drift_type, weight_diff, expected_weight, actual_weight
        )

        # 生成建议
        recommendations = self._generate_recommendations(
            drift_type, expected_drg, actual_drg, case_info
        )

        # 判断是否存在漂移
        has_drift = drift_type != "无漂移"

        result = DriftResult(
            has_drift=has_drift,
            drift_type=drift_type,
            weight_diff=weight_diff,
            risk_level=risk_level,
            expected_drg=expected_drg,
            actual_drg=actual_drg,
            expected_weight=expected_weight,
            actual_weight=actual_weight,
            explanation=explanation,
            recommendations=recommendations
        )

        # 记录到历史
        self._drift_history.append(result)

        return result

    def _classify_drift_type(
        self,
        expected_drg: str,
        actual_drg: str,
        weight_diff: float
    ) -> str:
        """分类漂移类型

        Args:
            expected_drg: 预期 DRG 代码
            actual_drg: 实际 DRG 代码
            weight_diff: 权重差异（绝对值）

        Returns:
            str: 漂移类型
        """
        # DRG 代码完全不同
        if expected_drg != actual_drg:
            return "严重漂移"

        # DRG 代码相同，但权重差异较大
        if weight_diff > 0.5:
            return "显著漂移"

        # 权重差异在 0.2-0.5 之间
        if weight_diff >= 0.2:
            return "轻微漂移"

        # 权重差异 < 0.2
        return "无漂移"

    def _calculate_weight_diff(self, expected_drg: str, actual_drg: str) -> float:
        """计算权重差异

        Args:
            expected_drg: 预期 DRG 代码
            actual_drg: 实际 DRG 代码

        Returns:
            float: 权重差异（绝对值）
        """
        expected_weight = self._get_drg_weight(expected_drg)
        actual_weight = self._get_drg_weight(actual_drg)
        return abs(expected_weight - actual_weight)

    def _assign_risk_level(self, drift_type: str, weight_diff: float) -> str:
        """分配风险等级

        Args:
            drift_type: 漂移类型
            weight_diff: 权重差异

        Returns:
            str: 风险等级: 高/中/低
        """
        if drift_type == "严重漂移":
            return "高"
        elif drift_type == "显著漂移":
            return "高"
        elif drift_type == "轻微漂移":
            return "中"
        else:
            return "低"

    def _get_drg_weight(self, drg_code: str) -> float:
        """获取 DRG 权重

        Args:
            drg_code: DRG 代码

        Returns:
            float: 权重值，未找到返回 0.0
        """
        # 如果有 DRG 引擎，通过引擎查询
        if self.drg_engine is not None:
            info = self.drg_engine.get_drg_info(drg_code)
            if info is not None:
                return info.get("weight", 0.0)

        # 内置默认权重映射（常见 DRG）
        default_weights = {
            "999": 0.0,
            "FM11": 2.85,
            "FM21": 2.50,
            "FM31": 2.20,
            "BZ11": 1.80,
            "BZ21": 1.60,
            "EJ11": 1.50,
            "EJ21": 1.30,
            "GB11": 2.20,
            "GB21": 2.00,
            "GB31": 1.90,
            "LB11": 1.70,
            "PK11": 2.10,
            "PK21": 1.80,
            "FV11": 1.60,
            "OB11": 1.20,
        }

        # 精确匹配
        if drg_code in default_weights:
            return default_weights[drg_code]

        # 模糊匹配：取前4位
        for code, weight in default_weights.items():
            if drg_code.startswith(code[:4]) or code.startswith(drg_code[:4]):
                return weight

        # 默认返回 1.0
        return 1.0

    def _generate_explanation(
        self,
        expected_drg: str,
        actual_drg: str,
        drift_type: str,
        weight_diff: float,
        expected_weight: float,
        actual_weight: float
    ) -> str:
        """生成漂移说明

        Args:
            expected_drg: 预期 DRG 代码
            actual_drg: 实际 DRG 代码
            drift_type: 漂移类型
            weight_diff: 权重差异
            expected_weight: 预期权重
            actual_weight: 实际权重

        Returns:
            str: 漂移说明
        """
        if drift_type == "严重漂移":
            return (
                f"预期分组（{expected_drg}）与实际分组（{actual_drg}）完全不同。"
                f"可能存在编码错误、主要诊断选择不当或手术操作漏填的情况。"
                f"预期权重 {expected_weight}，实际权重 {actual_weight}，差异 {weight_diff:.2f}。"
            )
        elif drift_type == "显著漂移":
            return (
                f"分组代码一致（{actual_drg}），但权重差异较大。"
                f"预期权重 {expected_weight}，实际权重 {actual_weight}，差异 {weight_diff:.2f}。"
                f"建议检查是否存在遗漏的并发症/合并症，或主要诊断编码有误。"
            )
        elif drift_type == "轻微漂移":
            return (
                f"分组代码一致（{actual_drg}），存在轻微权重差异。"
                f"预期权重 {expected_weight}，实际权重 {actual_weight}，差异 {weight_diff:.2f}。"
                f"建议关注是否有可补充的并发断症编码。"
            )
        else:
            return (
                f"分组一致（{actual_drg}），权重差异极小（{weight_diff:.2f}），无明显漂移。"
            )

    def _generate_recommendations(
        self,
        drift_type: str,
        expected_drg: str,
        actual_drg: str,
        case_info: Optional[Dict[str, Any]] = None
    ) -> List[str]:
        """生成编码建议

        Args:
            drift_type: 漂移类型
            expected_drg: 预期 DRG 代码
            actual_drg: 实际 DRG 代码
            case_info: 病例信息

        Returns:
            List[str]: 建议列表
        """
        recommendations = []

        if drift_type == "严重漂移":
            recommendations.append("建议复核主要诊断选择是否准确")
            recommendations.append("建议检查手术操作编码是否完整")
            recommendations.append("建议核对是否存在漏填的诊断编码")
            recommendations.append("如 DRG 权重差异过大，建议提交病案讨论")

        elif drift_type == "显著漂移":
            recommendations.append("建议检查是否有未编入的并发症/合并症")
            recommendations.append("建议核对诊断编码的特异性是否足够")
            recommendations.append("关注并发断症是否达到 MCC/CC 级别")

        elif drift_type == "轻微漂移":
            recommendations.append("可关注是否有轻微并发症可补充编码")
            recommendations.append("权重差异在可接受范围内，建议持续观察")

        else:
            recommendations.append("分组结果正常，无需特殊处理")

        return recommendations

    def get_drift_summary(
        self,
        drift_results: Optional[List[DriftResult]] = None
    ) -> Dict[str, Any]:
        """生成漂移汇总报告

        Args:
            drift_results: 漂移结果列表，None 时使用内部历史记录

        Returns:
            Dict: 漂移汇总报告
        """
        if drift_results is None:
            drift_results = self._drift_history

        if not drift_results:
            return {
                "total_cases": 0,
                "drift_cases": 0,
                "drift_rate": 0.0,
                "risk_distribution": {"高": 0, "中": 0, "低": 0},
                "drift_type_distribution": {"严重漂移": 0, "显著漂移": 0, "轻微漂移": 0, "无漂移": 0},
                "avg_weight_diff": 0.0,
                "high_risk_cases": []
            }

        total = len(drift_results)
        drift_cases = sum(1 for r in drift_results if r.has_drift)
        drift_rate = drift_cases / total if total > 0 else 0.0

        risk_dist = {"高": 0, "中": 0, "低": 0}
        drift_type_dist = {"严重漂移": 0, "显著漂移": 0, "轻微漂移": 0, "无漂移": 0}
        weight_diffs = []
        high_risk_cases = []

        for result in drift_results:
            risk_dist[result.risk_level] += 1
            drift_type_dist[result.drift_type] += 1
            weight_diffs.append(result.weight_diff)

            if result.risk_level == "高":
                high_risk_cases.append({
                    "expected_drg": result.expected_drg,
                    "actual_drg": result.actual_drg,
                    "drift_type": result.drift_type,
                    "explanation": result.explanation
                })

        avg_weight_diff = sum(weight_diffs) / len(weight_diffs) if weight_diffs else 0.0

        return {
            "total_cases": total,
            "drift_cases": drift_cases,
            "drift_rate": round(drift_rate, 4),
            "risk_distribution": risk_dist,
            "drift_type_distribution": drift_type_dist,
            "avg_weight_diff": round(avg_weight_diff, 4),
            "high_risk_cases": high_risk_cases
        }


# 便捷函数
def detect_drift(
    expected_drg: str,
    actual_drg: str,
    case_info: Optional[Dict[str, Any]] = None,
    drg_engine=None
) -> DriftResult:
    """便捷函数：检测分组漂移

    Args:
        expected_drg: 医生预期 DRG 代码
        actual_drg: 实际分组 DRG 代码
        case_info: 病例信息（可选）
        drg_engine: DRG 规则引擎实例（可选）

    Returns:
        DriftResult: 漂移检测结果
    """
    detector = DriftDetector(drg_engine)
    return detector.detect_drift(expected_drg, actual_drg, case_info)
