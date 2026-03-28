"""LLM 编码建议模块

基于 DRG 分组结果和漂移情况，调用 LLM API 生成编码建议。
建议类型：主诊断选择建议、附加诊断补充建议、手术操作编码建议、主要诊断变更建议。
本模块只生成「编码调整建议」，不改变诊疗事实。
"""
import json
import logging
from dataclasses import dataclass
from typing import Optional, Dict, Any, List

from .config import config

logger = logging.getLogger(__name__)


@dataclass
class CodingSuggestion:
    """编码建议"""
    code: str  # 建议的编码
    name: str  # 编码名称
    suggestion_type: str  # 建议类型: 主诊断选择/附加诊断补充/手术操作编码/主要诊断变更
    reason: str  # 建议理由
    expected_weight_change: float  # 预期权重变化
    confidence: float  # 置信度 0-1


@dataclass
class CodingAdviceResult:
    """编码建议结果"""
    current_drg: str  # 当前 DRG 代码
    target_drg_hint: Optional[str]  # 目标 DRG 提示（可选）
    suggestions: List[CodingSuggestion]  # 建议列表
    raw_response: Optional[str]  # 原始 LLM 响应（调试用）
    is_mock: bool  # 是否为 mock 结果


class CodingAdvisor:
    """LLM 编码建议生成器

    基于病例信息和 DRG 分组结果，调用 LLM 生成编码建议。
    建议只涉及编码调整，不改变诊疗事实。
    """

    def __init__(self, api_provider: str = "openai"):
        """初始化编码建议生成器

        Args:
            api_provider: API 提供商 ("openai" 或 "anthropic")
        """
        self.api_provider = api_provider
        self._setup_logging()

    def _setup_logging(self):
        """设置日志"""
        logging.basicConfig(
            level=getattr(logging, config.LOG_LEVEL, logging.INFO),
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )

    def suggest_coding(
        self,
        case_info: Dict[str, Any],
        current_drg: str,
        target_drg_hint: Optional[str] = None
    ) -> CodingAdviceResult:
        """生成编码建议

        Args:
            case_info: 病例信息，包含：
                - patient_id: 患者ID
                - age: 年龄
                - gender: 性别
                - main_diag_icd10: 主要诊断 ICD-10 编码
                - secondary_diag_icd10s: 附加诊断 ICD-10 编码列表
                - operation_icd9_cm3s: 手术操作 ICD-9-CM-3 编码列表
            current_drg: 当前 DRG 分组代码
            target_drg_hint: 目标 DRG 提示（可选，用于引导建议方向）

        Returns:
            CodingAdviceResult: 编码建议结果
        """
        # 构建 prompt
        prompt = self._build_prompt(case_info, current_drg, target_drg_hint)

        # 检查是否有 API key
        if config.has_any_llm_key():
            try:
                raw_response = self._call_llm_api(prompt)
                suggestions = self.parse_llm_response(raw_response)
                return CodingAdviceResult(
                    current_drg=current_drg,
                    target_drg_hint=target_drg_hint,
                    suggestions=suggestions,
                    raw_response=raw_response,
                    is_mock=False
                )
            except Exception as e:
                logger.warning(f"LLM API 调用失败，使用 mock 建议: {e}")
                return self._mock_suggest(case_info, current_drg, target_drg_hint)
        else:
            logger.info("无 API Key，使用 mock 建议")
            return self._mock_suggest(case_info, current_drg, target_drg_hint)

    def _build_prompt(
        self,
        case_info: Dict[str, Any],
        current_drg: str,
        target_drg_hint: Optional[str] = None
    ) -> str:
        """构建 LLM prompt

        Args:
            case_info: 病例信息
            current_drg: 当前 DRG 代码
            target_drg_hint: 目标 DRG 提示

        Returns:
            str: 构建的 prompt
        """
        # 提取病例关键信息
        patient_id = case_info.get("patient_id", "未知")
        age = case_info.get("age", "未知")
        gender = case_info.get("gender", "未知")
        main_diag = case_info.get("main_diag_icd10", "")
        secondary_diag = case_info.get("secondary_diag_icd10s", [])
        operations = case_info.get("operation_icd9_cm3s", [])

        secondary_str = ", ".join(secondary_diag) if secondary_diag else "无"
        operation_str = ", ".join(operations) if operations else "无"

        gender_str = "男性" if gender == "M" else "女性" if gender == "F" else gender

        prompt = f"""你是医院医保办的工作人员，擅长 DRG 医保结算编码核查和指导。

当前任务：根据以下病案信息，分析 DRG 分组是否合理，并给出编码调整建议。

【病案信息】
- 患者ID: {patient_id}
- 年龄: {age}岁
- 性别: {gender_str}
- 主要诊断: {main_diag}
- 附加诊断: {secondary_str}
- 手术操作: {operation_str}
- 当前DRG分组: {current_drg}
"""

        if target_drg_hint:
            prompt += f"- 目标DRG（参考）: {target_drg_hint}\n"

        prompt += """
【重要约束】
1. 只生成编码调整建议，不改变诊疗事实
2. 建议应符合医保结算规范和 ICD 编码规则
3. 权重变化是指调整后预期权重与当前权重的差值
4. 置信度基于建议的确定程度，0-1 之间

【建议类型】
- 主诊断选择：建议更换主要诊断编码
- 附加诊断补充：建议增加或修改附加诊断编码（MCC/CC）
- 手术操作编码：建议增加或修改手术操作编码
- 主要诊断变更：从低权重 DRG 路径变更到高权重 DRG 路径

【输出格式】
请以 JSON 格式输出建议列表：
{
    "suggestions": [
        {
            "code": "建议的编码",
            "name": "编码名称",
            "suggestion_type": "建议类型（主诊断选择/附加诊断补充/手术操作编码/主要诊断变更）",
            "reason": "建议理由",
            "expected_weight_change": 0.5,
            "confidence": 0.85
        }
    ]
}

请仅输出 JSON，不要有其他说明文字：
"""
        return prompt

    def _call_llm_api(self, prompt: str) -> str:
        """调用 LLM API

        Args:
            prompt: 提示词

        Returns:
            str: LLM 响应文本

        Raises:
            Exception: API 调用失败时抛出异常
        """
        if self.api_provider == "openai" and config.has_openai_key():
            return self._call_openai(prompt)
        elif self.api_provider == "anthropic" and config.has_anthropic_key():
            return self._call_anthropic(prompt)
        else:
            raise ValueError(f"未配置 {self.api_provider} API Key")

    def _call_openai(self, prompt: str) -> str:
        """调用 OpenAI API

        Args:
            prompt: 提示词

        Returns:
            str: API 响应
        """
        try:
            import openai
        except ImportError:
            raise ImportError("请安装 openai 包: pip install openai")

        openai.api_key = config.OPENAI_API_KEY

        if config.DEBUG:
            logger.debug(f"OpenAI API Key: {config.OPENAI_API_KEY[:10]}...")

        response = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "你是一个专业的医院医保办编码指导助手。"},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=2000
        )

        return response.choices[0].message.content

    def _call_anthropic(self, prompt: str) -> str:
        """调用 Anthropic API

        Args:
            prompt: 提示词

        Returns:
            str: API 响应
        """
        try:
            import anthropic
        except ImportError:
            raise ImportError("请安装 anthropic 包: pip install anthropic")

        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)

        if config.DEBUG:
            logger.debug(f"Anthropic API Key: {config.ANTHROPIC_API_KEY[:10]}...")

        response = client.messages.create(
            model="claude-3-sonnet-20240229",
            max_tokens=2000,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )

        return response.content[0].text

    def parse_llm_response(self, raw_response: str) -> List[CodingSuggestion]:
        """解析 LLM JSON 响应

        Args:
            raw_response: 原始 LLM 响应文本

        Returns:
            List[CodingSuggestion]: 编码建议列表
        """
        suggestions = []

        try:
            # 尝试提取 JSON
            json_str = raw_response.strip()

            # 处理可能的 markdown 代码块
            if json_str.startswith("```"):
                lines = json_str.split("\n")
                json_str = "\n".join(lines[1:-1]) if lines[0].startswith("```") else json_str

            data = json.loads(json_str)

            for item in data.get("suggestions", []):
                suggestion = CodingSuggestion(
                    code=item.get("code", ""),
                    name=item.get("name", ""),
                    suggestion_type=item.get("suggestion_type", "附加诊断补充"),
                    reason=item.get("reason", ""),
                    expected_weight_change=float(item.get("expected_weight_change", 0.0)),
                    confidence=float(item.get("confidence", 0.5))
                )

                # 验证建议安全性
                if self._validate_suggestion(suggestion, item):
                    suggestions.append(suggestion)

        except json.JSONDecodeError as e:
            logger.warning(f"JSON 解析失败: {e}")
            # 尝试从文本中提取信息
            suggestions = self._fallback_parse(raw_response)

        return suggestions

    def _fallback_parse(self, raw_response: str) -> List[CodingSuggestion]:
        """备选解析方法

        当 JSON 解析失败时，尝试从文本中提取建议

        Args:
            raw_response: 原始响应文本

        Returns:
            List[CodingSuggestion]: 编码建议列表
        """
        suggestions = []

        # 简单的文本解析，作为 fallback
        if "主诊断" in raw_response or "主要诊断" in raw_response:
            suggestions.append(CodingSuggestion(
                code="待核查",
                name="主诊断编码建议",
                suggestion_type="主诊断选择",
                reason="建议复核主要诊断编码是否准确",
                expected_weight_change=0.0,
                confidence=0.3
            ))

        if "附加诊断" in raw_response or "并发症" in raw_response:
            suggestions.append(CodingSuggestion(
                code="待核查",
                name="附加诊断编码建议",
                suggestion_type="附加诊断补充",
                reason="建议检查是否有可补充的并发症编码",
                expected_weight_change=0.0,
                confidence=0.3
            ))

        return suggestions

    def _validate_suggestion(
        self,
        suggestion: CodingSuggestion,
        raw_item: Dict[str, Any]
    ) -> bool:
        """验证建议安全性

        确保建议只涉及编码调整，不改变诊疗事实

        Args:
            suggestion: 编码建议
            raw_item: 原始建议项

        Returns:
            bool: 是否通过验证
        """
        # 检查建议类型是否有效
        valid_types = ["主诊断选择", "附加诊断补充", "手术操作编码", "主要诊断变更"]
        if suggestion.suggestion_type not in valid_types:
            logger.warning(f"无效的建议类型: {suggestion.suggestion_type}")
            return False

        # 检查置信度范围
        if not 0 <= suggestion.confidence <= 1:
            logger.warning(f"无效的置信度: {suggestion.confidence}")
            return False

        # 检查权重变化范围（可以是负数）
        if abs(suggestion.expected_weight_change) > 5.0:
            logger.warning(f"可疑的权重变化: {suggestion.expected_weight_change}")
            return False

        # 检查编码是否为空
        if not suggestion.code or suggestion.code == "待核查":
            return True  # 允许 placeholder

        # 检查编码格式（简单验证）
        if len(suggestion.code) > 20:
            logger.warning(f"编码过长: {suggestion.code}")
            return False

        return True

    def _mock_suggest(
        self,
        case_info: Dict[str, Any],
        current_drg: str,
        target_drg_hint: Optional[str] = None
    ) -> CodingAdviceResult:
        """Mock 建议（无 API Key 或 API 调用失败时使用）

        Args:
            case_info: 病例信息
            current_drg: 当前 DRG 代码
            target_drg_hint: 目标 DRG 提示

        Returns:
            CodingAdviceResult: mock 建议结果
        """
        patient_id = case_info.get("patient_id", "未知")
        secondary_diag = case_info.get("secondary_diag_icd10s", [])
        operations = case_info.get("operation_icd9_cm3s", [])

        suggestions = []

        # 基于漂移类型生成 mock 建议
        if target_drg_hint and target_drg_hint != current_drg:
            # 预期升组或降组
            suggestions.append(CodingSuggestion(
                code="待补充",
                name="附加诊断编码补充建议",
                suggestion_type="附加诊断补充",
                reason="建议检查是否存在遗漏的并发症/合并症编码，以提高 DRG 分组准确性",
                expected_weight_change=0.3,
                confidence=0.6
            ))

            suggestions.append(CodingSuggestion(
                code="待确认",
                name="主诊断编码确认",
                suggestion_type="主诊断选择",
                reason="建议复核主要诊断编码选择是否符合 ICD-10 编码规则",
                expected_weight_change=0.2,
                confidence=0.5
            ))
        else:
            # DRG 一致，可能有 MCC/CC 问题
            if not secondary_diag:
                suggestions.append(CodingSuggestion(
                    code="待补充",
                    name="附加诊断编码补充建议",
                    suggestion_type="附加诊断补充",
                    reason="该病例无附加诊断，建议检查是否存在可编入的并发症/合并症",
                    expected_weight_change=0.15,
                    confidence=0.7
                ))

            if not operations:
                suggestions.append(CodingSuggestion(
                    code="待确认",
                    name="手术操作编码确认",
                    suggestion_type="手术操作编码",
                    reason="该病例无手术操作记录，如有手术/操作建议补充编码",
                    expected_weight_change=0.0,
                    confidence=0.4
                ))

        # 如果有手术操作，给出编码特异性建议
        if operations:
            suggestions.append(CodingSuggestion(
                code="ICD-9-CM-3",
                name="手术编码特异性建议",
                suggestion_type="手术操作编码",
                reason="建议核对手术操作编码的特异性和完整性",
                expected_weight_change=0.1,
                confidence=0.5
            ))

        # 默认返回低置信度建议
        if not suggestions:
            suggestions.append(CodingSuggestion(
                code="无需调整",
                name="编码无需调整",
                suggestion_type="主诊断选择",
                reason="当前编码分组合理，无需特殊调整",
                expected_weight_change=0.0,
                confidence=0.9
            ))

        return CodingAdviceResult(
            current_drg=current_drg,
            target_drg_hint=target_drg_hint,
            suggestions=suggestions,
            raw_response="[MOCK] 无 API Key，使用模拟建议",
            is_mock=True
        )


# 便捷函数
def suggest_coding(
    case_info: Dict[str, Any],
    current_drg: str,
    target_drg_hint: Optional[str] = None,
    api_provider: str = "openai"
) -> CodingAdviceResult:
    """便捷函数：生成编码建议

    Args:
        case_info: 病例信息
        current_drg: 当前 DRG 代码
        target_drg_hint: 目标 DRG 提示（可选）
        api_provider: API 提供商

    Returns:
        CodingAdviceResult: 编码建议结果
    """
    advisor = CodingAdvisor(api_provider=api_provider)
    return advisor.suggest_coding(case_info, current_drg, target_drg_hint)