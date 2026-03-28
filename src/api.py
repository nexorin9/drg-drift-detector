"""FastAPI REST API 服务

提供 DRG 预分组与漂移预警系统的 RESTful API 接口：
- POST /analyze: 单病例分析
- POST /analyze/batch: 批量分析
- GET /health: 健康检查
- GET /drg/{drg_code}: DRG 代码详情查询
"""

import logging
import time
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from .schemas import (
    CaseInput,
    DRGResult,
    DriftResult,
    CodingSuggestion,
    AnalysisResponse,
    BatchAnalysisRequest,
    BatchAnalysisResponse,
    DRGDetailResponse,
    ErrorResponse,
    HealthResponse,
)
from .drg_engine import DRGRuleEngine, DRGResult as EngineDRGResult
from .drift_detector import DriftDetector
from .coding_advisor import CodingAdvisor, CodingSuggestion as AdvisorSuggestion
from .config import config

# 配置日志
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL, logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# 创建 FastAPI 应用
app = FastAPI(
    title="DRG 预分组与分组漂移预警系统",
    description="在医生提交病案首页前，用 AI 实时预测 DRG 分组结果，并与医生的「预期分组」做比对，提前预警分组漂移，同时给出编码建议。",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# 配置 CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应限制具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# 请求日志中间件
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """记录每个请求的日志"""
    start_time = time.time()

    # 记录请求信息
    logger.info(f"请求: {request.method} {request.url.path}")

    # 处理请求
    response = await call_next(request)

    # 记录响应信息
    process_time = time.time() - start_time
    logger.info(
        f"响应: {request.method} {request.url.path} - "
        f"状态码: {response.status_code} - 耗时: {process_time:.3f}s"
    )

    return response


# 全局异常处理器
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """HTTP 异常处理"""
    logger.warning(f"HTTP 异常: {exc.status_code} - {exc.detail}")
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            error_code=f"HTTP_{exc.status_code}",
            error_message=exc.detail,
            detail=str(request.url)
        ).model_dump()
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """请求验证异常处理"""
    logger.warning(f"验证错误: {exc.errors()}")
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=ErrorResponse(
            error_code="VALIDATION_ERROR",
            error_message="输入参数验证失败",
            detail=str(exc.errors())
        ).model_dump()
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """通用异常处理"""
    logger.error(f"内部错误: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            error_code="INTERNAL_ERROR",
            error_message="服务器内部错误",
            detail=str(exc)
        ).model_dump()
    )


# 全局引擎实例（延迟初始化）
_engine: Optional[DRGRuleEngine] = None
_drift_detector: Optional[DriftDetector] = None
_coding_advisor: Optional[CodingAdvisor] = None


def get_engine() -> DRGRuleEngine:
    """获取或初始化 DRG 引擎"""
    global _engine
    if _engine is None:
        _engine = DRGRuleEngine(data_dir=config.DATA_DIR)
        _engine.load_mappings()
        logger.info("DRG 规则引擎初始化完成")
    return _engine


def get_drift_detector() -> DriftDetector:
    """获取或初始化漂移检测器"""
    global _drift_detector
    if _drift_detector is None:
        _drift_detector = DriftDetector(drg_engine=get_engine())
        logger.info("漂移检测器初始化完成")
    return _drift_detector


def get_coding_advisor() -> CodingAdvisor:
    """获取或初始化编码建议器"""
    global _coding_advisor
    if _coding_advisor is None:
        _coding_advisor = CodingAdvisor()
        logger.info("编码建议器初始化完成")
    return _coding_advisor


def _engine_result_to_schema(result: EngineDRGResult) -> DRGResult:
    """将引擎 DRG 结果转换为 API Schema"""
    return DRGResult(
        drg_code=result.drg_code,
        drg_name=result.drg_name,
        weight=result.weight,
        grouping_reason="; ".join(result.grouping_reasons),
        adrg_code=result.adrg_code,
        mcc_cc_level=result.mcc_cc_level,
    )


def _drift_result_to_schema(result) -> DriftResult:
    """将漂移结果转换为 API Schema"""
    drift_code_change = None
    if result.expected_drg != result.actual_drg:
        drift_code_change = f"{result.expected_drg} → {result.actual_drg}"

    return DriftResult(
        drift_type=result.drift_type,
        drift_code_change=drift_code_change,
        weight_diff=result.weight_diff,
        risk_level=result.risk_level,
        drift_description=result.explanation,
    )


def _advisor_suggestion_to_schema(suggestion: AdvisorSuggestion) -> CodingSuggestion:
    """将建议结果转换为 API Schema"""
    return CodingSuggestion(
        suggestion_type=suggestion.suggestion_type,
        code=suggestion.code,
        code_name=suggestion.name,
        reason=suggestion.reason,
        expected_weight_change=suggestion.expected_weight_change,
        confidence=suggestion.confidence,
    )


# API 端点定义

@app.get("/health", response_model=HealthResponse, tags=["系统"])
async def health_check():
    """健康检查接口

    检查服务状态和引擎加载情况。
    """
    engine = get_engine()
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        drift_engine_loaded=engine._loaded
    )


@app.post("/analyze", response_model=AnalysisResponse, tags=["分析"])
async def analyze_case(case_input: CaseInput):
    """单病例分析接口

    接收病例信息，返回 DRG 预分组结果、漂移检测结果和编码建议。

    Args:
        case_input: 病例输入信息

    Returns:
        AnalysisResponse: 完整分析响应
    """
    logger.info(f"分析病例: {case_input.patient_id}")

    # 获取引擎
    engine = get_engine()
    drift_detector = get_drift_detector()
    coding_advisor = get_coding_advisor()

    # Step 1: DRG 分组
    icd10_codes = [case_input.main_diag_icd10] + case_input.secondary_diag_icd10s
    engine_result = engine.group_drg(
        icd10_codes=icd10_codes,
        icd9_cm3_codes=case_input.operation_icd9_cm3s,
        age=case_input.age,
        gender=case_input.gender
    )
    drg_result = _engine_result_to_schema(engine_result)

    # Step 2: 漂移检测（如果提供了预期 DRG）
    drift_result = None
    if case_input.expected_drg_code:
        drift = drift_detector.detect_drift(
            expected_drg=case_input.expected_drg_code,
            actual_drg=drg_result.drg_code,
            case_info=case_input.model_dump()
        )
        drift_result = _drift_result_to_schema(drift)

    # Step 3: 编码建议
    case_info = case_input.model_dump()
    target_drg_hint = case_input.expected_drg_code if case_input.expected_drg_code else None
    advice_result = coding_advisor.suggest_coding(
        case_info=case_info,
        current_drg=drg_result.drg_code,
        target_drg_hint=target_drg_hint
    )
    suggestions = [_advisor_suggestion_to_schema(s) for s in advice_result.suggestions]

    return AnalysisResponse(
        input=case_input,
        drg_result=drg_result,
        drift_result=drift_result,
        coding_suggestions=suggestions
    )


@app.post("/analyze/batch", response_model=BatchAnalysisResponse, tags=["分析"])
async def analyze_batch(batch_request: BatchAnalysisRequest):
    """批量分析接口

    接收病例列表，返回批量分析结果统计和各病例详情。

    Args:
        batch_request: 批量分析请求

    Returns:
        BatchAnalysisResponse: 批量分析响应
    """
    logger.info(f"批量分析: {len(batch_request.cases)} 个病例")

    engine = get_engine()
    drift_detector = get_drift_detector()
    coding_advisor = get_coding_advisor()

    results = []
    high_risk_count = 0
    medium_risk_count = 0
    low_risk_count = 0

    for case_input in batch_request.cases:
        # DRG 分组
        icd10_codes = [case_input.main_diag_icd10] + case_input.secondary_diag_icd10s
        engine_result = engine.group_drg(
            icd10_codes=icd10_codes,
            icd9_cm3_codes=case_input.operation_icd9_cm3s,
            age=case_input.age,
            gender=case_input.gender
        )
        drg_result = _engine_result_to_schema(engine_result)

        # 漂移检测
        drift_result = None
        if case_input.expected_drg_code:
            drift = drift_detector.detect_drift(
                expected_drg=case_input.expected_drg_code,
                actual_drg=drg_result.drg_code,
                case_info=case_input.model_dump()
            )
            drift_result = _drift_result_to_schema(drift)

            # 统计风险等级
            if drift_result.risk_level == "高":
                high_risk_count += 1
            elif drift_result.risk_level == "中":
                medium_risk_count += 1
            else:
                low_risk_count += 1

        # 编码建议
        case_info = case_input.model_dump()
        target_drg_hint = case_input.expected_drg_code if case_input.expected_drg_code else None
        advice_result = coding_advisor.suggest_coding(
            case_info=case_info,
            current_drg=drg_result.drg_code,
            target_drg_hint=target_drg_hint
        )
        suggestions = [_advisor_suggestion_to_schema(s) for s in advice_result.suggestions]

        results.append(AnalysisResponse(
            input=case_input,
            drg_result=drg_result,
            drift_result=drift_result,
            coding_suggestions=suggestions
        ))

    drift_cases_count = high_risk_count + medium_risk_count

    return BatchAnalysisResponse(
        total_cases=len(results),
        drift_cases_count=drift_cases_count,
        high_risk_count=high_risk_count,
        medium_risk_count=medium_risk_count,
        low_risk_count=low_risk_count,
        results=results
    )


@app.get("/drg/{drg_code}", response_model=DRGDetailResponse, tags=["查询"])
async def get_drg_detail(drg_code: str):
    """DRG 代码详情查询

    根据 DRG 代码查询详细信息，包括名称、权重、所属 ADRG、适用编码等。

    Args:
        drg_code: DRG 代码

    Returns:
        DRGDetailResponse: DRG 详情
    """
    logger.info(f"查询 DRG: {drg_code}")

    engine = get_engine()
    drg_info = engine.get_drg_info(drg_code)

    if drg_info is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"DRG 代码 '{drg_code}' 未找到"
        )

    # 获取 ADRG 信息
    adrg_code = drg_info.get("adrg_code", "")
    adrg_name = drg_info.get("adrg_name", "")
    applicable_icd10s = drg_info.get("applicable_icd10s", [])
    applicable_icd9_cm3s = drg_info.get("applicable_icd9_cm3s", [])
    mdc_code = drg_info.get("mdc_code")
    reference_fee = drg_info.get("reference_fee")

    return DRGDetailResponse(
        drg_code=drg_code,
        drg_name=drg_info.get("drg_name", ""),
        weight=drg_info.get("weight", 0.0),
        adrg_code=adrg_code,
        adrg_name=adrg_name,
        mdc_code=mdc_code,
        applicable_icd10s=applicable_icd10s,
        applicable_icd9_cm3s=applicable_icd9_cm3s,
        reference_fee=reference_fee
    )
