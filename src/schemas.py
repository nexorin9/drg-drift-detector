"""Pydantic 数据模型定义模块

定义 DRG 预分组与漂移预警系统的所有 API 数据模型。
"""

from typing import List, Optional
from pydantic import BaseModel, Field


class CaseInput(BaseModel):
    """病例输入模型"""
    patient_id: str = Field(..., description="患者唯一标识ID")
    age: int = Field(..., ge=0, le=150, description="患者年龄")
    gender: str = Field(..., pattern="^(M|F)$", description="性别：M=男性，F=女性")
    main_diag_icd10: str = Field(..., description="主要诊断 ICD-10 编码")
    secondary_diag_icd10s: List[str] = Field(
        default_factory=list,
        description="附加诊断 ICD-10 编码列表，多个用分号分隔"
    )
    operation_icd9_cm3s: List[str] = Field(
        default_factory=list,
        description="手术操作 ICD-9-CM-3 编码列表，多个用分号分隔"
    )
    expected_drg_code: Optional[str] = Field(
        None,
        description="医生预期 DRG 分组代码（可选）"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "PAT001",
                "age": 65,
                "gender": "M",
                "main_diag_icd10": "I21.0",
                "secondary_diag_icd10s": ["I10", "E11.9"],
                "operation_icd9_cm3s": ["36.06", "36.07"],
                "expected_drg_code": "F13"
            }
        }


class DRGResult(BaseModel):
    """DRG 分组结果模型"""
    drg_code: str = Field(..., description="DRG 分组代码")
    drg_name: str = Field(..., description="DRG 分组名称")
    weight: float = Field(..., ge=0, description="DRG 相对权重")
    grouping_reason: str = Field(..., description="分组理由说明")
    adrg_code: Optional[str] = Field(None, description="所属 ADRG 代码")
    mcc_cc_level: Optional[str] = Field(
        None,
        description="MCC/CC 等级：MCC=主要并发症，CC=并发症，None=无并发症"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "drg_code": "F13",
                "drg_name": "慢性缺血性心脏病，不伴并发症",
                "weight": 1.02,
                "grouping_reason": "根据主诊断 I21.0（急性前壁心肌梗死）和手术操作 36.06（冠脉支架植入）分组",
                "adrg_code": "F13",
                "mcc_cc_level": "CC"
            }
        }


class DriftResult(BaseModel):
    """漂移检测结果模型"""
    drift_type: str = Field(
        ...,
        description="漂移类型：严重漂移/显著漂移/轻微漂移/无漂移"
    )
    drift_code_change: Optional[str] = Field(
        None,
        description="DRG 代码变化说明（如从 F13 → G13）"
    )
    weight_diff: float = Field(0, description="权重差异值")
    risk_level: str = Field(
        ...,
        description="风险等级：高/中/低"
    )
    drift_description: str = Field(..., description="漂移详情描述")

    class Config:
        json_schema_extra = {
            "example": {
                "drift_type": "显著漂移",
                "drift_code_change": "F13 → G13",
                "weight_diff": 0.75,
                "risk_level": "高",
                "drift_description": "实际分组与预期分组 DRG 代码不同，权重差异 0.75"
            }
        }


class CodingSuggestion(BaseModel):
    """编码建议模型"""
    suggestion_type: str = Field(
        ...,
        description="建议类型：主诊断选择/附加诊断补充/手术操作编码/诊断变更"
    )
    code: str = Field(..., description="建议的 ICD 编码")
    code_name: str = Field(..., description="编码对应的名称")
    reason: str = Field(..., description="建议理由")
    expected_weight_change: float = Field(
        0,
        description="预期权重变化（正数表示权重增加）"
    )
    confidence: float = Field(
        ...,
        ge=0,
        le=1,
        description="建议置信度 0-1"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "suggestion_type": "主诊断选择",
                "code": "I21.0",
                "code_name": "急性前壁心肌梗死",
                "reason": "当前主诊断选择正确，建议保留",
                "expected_weight_change": 0,
                "confidence": 0.95
            }
        }


class AnalysisResponse(BaseModel):
    """完整分析响应模型"""
    input: CaseInput = Field(..., description="原始输入病例信息")
    drg_result: DRGResult = Field(..., description="DRG 分组结果")
    drift_result: Optional[DriftResult] = Field(
        None,
        description="漂移检测结果（当提供 expected_drg_code 时返回）"
    )
    coding_suggestions: List[CodingSuggestion] = Field(
        default_factory=list,
        description="编码建议列表"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "input": {
                    "patient_id": "PAT001",
                    "age": 65,
                    "gender": "M",
                    "main_diag_icd10": "I21.0",
                    "secondary_diag_icd10s": ["I10", "E11.9"],
                    "operation_icd9_cm3s": ["36.06", "36.07"],
                    "expected_drg_code": "F13"
                },
                "drg_result": {
                    "drg_code": "F13",
                    "drg_name": "慢性缺血性心脏病，不伴并发症",
                    "weight": 1.02,
                    "grouping_reason": "根据主诊断 I21.0 分组",
                    "adrg_code": "F13",
                    "mcc_cc_level": "CC"
                },
                "drift_result": {
                    "drift_type": "无漂移",
                    "weight_diff": 0.15,
                    "risk_level": "低",
                    "drift_description": "预期与实际分组基本一致"
                },
                "coding_suggestions": []
            }
        }


class BatchAnalysisRequest(BaseModel):
    """批量分析请求模型"""
    cases: List[CaseInput] = Field(..., min_length=1, description="病例列表")

    class Config:
        json_schema_extra = {
            "example": {
                "cases": [
                    {
                        "patient_id": "PAT001",
                        "age": 65,
                        "gender": "M",
                        "main_diag_icd10": "I21.0",
                        "secondary_diag_icd10s": ["I10"],
                        "operation_icd9_cm3s": ["36.06"],
                        "expected_drg_code": "F13"
                    }
                ]
            }
        }


class BatchAnalysisResponse(BaseModel):
    """批量分析响应模型"""
    total_cases: int = Field(..., description="总病例数")
    drift_cases_count: int = Field(..., description="漂移病例数")
    high_risk_count: int = Field(0, description="高风险病例数")
    medium_risk_count: int = Field(0, description="中风险病例数")
    low_risk_count: int = Field(0, description="低风险病例数")
    results: List[AnalysisResponse] = Field(
        default_factory=list,
        description="各病例分析结果"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "total_cases": 30,
                "drift_cases_count": 8,
                "high_risk_count": 2,
                "medium_risk_count": 3,
                "low_risk_count": 3,
                "results": []
            }
        }


class DRGDetailResponse(BaseModel):
    """DRG 详情响应模型"""
    drg_code: str = Field(..., description="DRG 代码")
    drg_name: str = Field(..., description="DRG 名称")
    weight: float = Field(..., description="相对权重")
    adrg_code: str = Field(..., description="所属 ADRG 代码")
    adrg_name: str = Field(..., description="ADRG 名称")
    mdc_code: Optional[str] = Field(None, description="所属 MDC 代码")
    applicable_icd10s: List[str] = Field(
        default_factory=list,
        description="适用的主要 ICD-10 编码"
    )
    applicable_icd9_cm3s: List[str] = Field(
        default_factory=list,
        description="适用的 ICD-9-CM-3 编码"
    )
    reference_fee: Optional[float] = Field(
        None,
        description="参考费用（元）"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "drg_code": "F13",
                "drg_name": "慢性缺血性心脏病，不伴并发症",
                "weight": 1.02,
                "adrg_code": "F13",
                "adrg_name": "缺血性心脏病",
                "mdc_code": "F",
                "applicable_icd10s": ["I20.0", "I21.0", "I22.0"],
                "applicable_icd9_cm3s": ["36.06", "36.07"],
                "reference_fee": 15000.0
            }
        }


class ErrorResponse(BaseModel):
    """统一错误响应模型"""
    error_code: str = Field(..., description="错误代码")
    error_message: str = Field(..., description="错误信息")
    detail: Optional[str] = Field(None, description="详细错误描述")

    class Config:
        json_schema_extra = {
            "example": {
                "error_code": "VALIDATION_ERROR",
                "error_message": "输入参数验证失败",
                "detail": "age 字段必须大于 0"
            }
        }


class HealthResponse(BaseModel):
    """健康检查响应模型"""
    status: str = Field(..., description="服务状态")
    version: str = Field(..., description="服务版本")
    drift_engine_loaded: bool = Field(..., description="DRG 引擎是否已加载")

    class Config:
        json_schema_extra = {
            "example": {
                "status": "healthy",
                "version": "1.0.0",
                "drift_engine_loaded": True
            }
        }
