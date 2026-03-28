"""DRG 分组规则引擎

实现 DRG 分组的核心逻辑，包括：
- 从 JSON 文件加载 ICD-10 诊断码 → ADRG 映射表
- 手术操作码 → ADRG 映射表
- MCC/CC 矩阵表
- 核心 DRG 分组表
- DRG 权重表
"""
import json
from pathlib import Path
from typing import List, Optional, Dict, Any, Tuple
from dataclasses import dataclass


@dataclass
class DRGResult:
    """DRG 分组结果"""
    drg_code: str  # DRG 代码
    drg_name: str  # DRG 名称
    weight: float  # 权重
    grouping_reasons: List[str]  # 分组理由
    adrg_code: str  # 所属 ADRG
    adrg_name: str  # ADRG 名称
    mcc_cc_level: str  # MCC/CC 级别 (MCC/CC/None)


class DRGRuleEngine:
    """DRG 分组规则引擎"""

    def __init__(self, data_dir: Optional[Path] = None):
        """初始化 DRG 规则引擎

        Args:
            data_dir: 数据目录路径，默认为项目 data/ 目录
        """
        if data_dir is None:
            data_dir = Path(__file__).parent.parent / "data"
        self.data_dir = Path(data_dir)

        # 数据存储
        self.adrg_mapping: Dict[str, Dict[str, Any]] = {}  # ICD-10 → ADRG 映射
        self.operation_mapping: Dict[str, Dict[str, Any]] = {}  # ICD-9-CM-3 → ADRG 映射
        self.mcc_cc_matrix: Dict[str, Dict[str, str]] = {}  # MCC/CC 矩阵
        self.drg_grouping_rules: Dict[str, Dict[str, Any]] = {}  # DRG 分组规则
        self.drg_weights: Dict[str, Dict[str, Any]] = {}  # DRG 权重

        # 标记是否已加载
        self._loaded = False

    def load_mappings(self) -> bool:
        """加载所有映射文件

        Returns:
            bool: 所有文件是否加载成功
        """
        success = True

        # 加载 ICD-10 → ADRG 映射
        adrg_file = self.data_dir / "adrg_mapping.json"
        if adrg_file.exists():
            with open(adrg_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.adrg_mapping = {item["icd10"]: item for item in data.get("mappings", [])}
        else:
            success = False

        # 加载手术操作码 → ADRG 映射
        op_file = self.data_dir / "operation_mapping.json"
        if op_file.exists():
            with open(op_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.operation_mapping = {item["icd9_cm3"]: item for item in data.get("mappings", [])}
        else:
            success = False

        # 加载 MCC/CC 矩阵
        mcc_file = self.data_dir / "mcc_cc_matrix.json"
        if mcc_file.exists():
            with open(mcc_file, "r", encoding="utf-8") as f:
                self.mcc_cc_matrix = json.load(f)
        else:
            success = False

        # 加载 DRG 分组规则
        rules_file = self.data_dir / "drg_grouping_rules.json"
        if rules_file.exists():
            with open(rules_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.drg_grouping_rules = {item["key"]: item for item in data.get("rules", [])}
        else:
            success = False

        # 加载 DRG 权重
        weights_file = self.data_dir / "drg_weights.json"
        if weights_file.exists():
            with open(weights_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.drg_weights = {item["drg_code"]: item for item in data.get("weights", [])}
        else:
            success = False

        self._loaded = success
        return success

    def group_drg(
        self,
        icd10_codes: List[str],
        icd9_cm3_codes: List[str],
        age: int,
        gender: str
    ) -> DRGResult:
        """执行 DRG 分组

        Args:
            icd10_codes: ICD-10 诊断码列表（主诊断在前）
            icd9_cm3_codes: ICD-9-CM-3 手术操作码列表
            age: 患者年龄
            gender: 性别（M/F/其他）

        Returns:
            DRGResult: 分组结果
        """
        # 如果数据未加载，尝试加载
        if not self._loaded:
            self.load_mappings()

        # Step 1: 匹配 ADRG
        adrg_info = self._match_adrg(icd10_codes, icd9_cm3_codes)

        if adrg_info is None:
            # 无法匹配到 ADRG，返回未分类
            return DRGResult(
                drg_code="999",
                drg_name="未分类",
                weight=0.0,
                grouping_reasons=["无法匹配到有效的 ADRG 分组"],
                adrg_code="",
                adrg_name="",
                mcc_cc_level="None"
            )

        adrg_code = adrg_info["adrg_code"]
        adrg_name = adrg_info["adrg_name"]
        adrg_type = adrg_info.get("type", "内科")  # 外科/内科/非手术
        reasons = [f"匹配到 {adrg_code} {adrg_name}（{adrg_type}）"]

        # Step 2: 应用 MCC/CC 规则
        mcc_cc_level, mcc_cc_reasons = self._apply_mcc_cc(icd10_codes)
        reasons.extend(mcc_cc_reasons)

        # Step 3: 获取最终 DRG 代码
        drg_code = self._get_drg_code(adrg_code, mcc_cc_level, adrg_type)
        reasons.append(f"DRG 分组: {drg_code}")

        # Step 4: 获取 DRG 权重
        drg_name, weight = self._get_weight(drg_code)

        return DRGResult(
            drg_code=drg_code,
            drg_name=drg_name,
            weight=weight,
            grouping_reasons=reasons,
            adrg_code=adrg_code,
            adrg_name=adrg_name,
            mcc_cc_level=mcc_cc_level
        )

    def _match_adrg(
        self,
        icd10_codes: List[str],
        icd9_cm3_codes: List[str]
    ) -> Optional[Dict[str, Any]]:
        """匹配 ADRG

        匹配规则：
        1. 优先根据手术操作码匹配（外科组）
        2. 其次根据主诊断匹配（内科组/非手术组）

        Args:
            icd10_codes: ICD-10 诊断码列表
            icd9_cm3_codes: ICD-9-CM-3 手术操作码列表

        Returns:
            匹配的 ADRG 信息，或 None
        """
        # 优先检查手术操作码匹配（外科手术组）
        for op_code in icd9_cm3_codes:
            # 精确匹配
            if op_code in self.operation_mapping:
                return self.operation_mapping[op_code]
            # 前缀匹配（主操作码）
            for map_code, map_info in self.operation_mapping.items():
                if op_code.startswith(map_code) or map_code.startswith(op_code):
                    return map_info

        # 检查主诊断匹配
        main_diag = icd10_codes[0] if icd10_codes else ""

        # 精确匹配
        if main_diag in self.adrg_mapping:
            return self.adrg_mapping[main_diag]

        # 前缀匹配
        for diag_code, diag_info in self.adrg_mapping.items():
            if main_diag.startswith(diag_code) or diag_code.startswith(main_diag):
                return diag_info

        # 检查附加诊断是否有匹配
        for diag in icd10_codes[1:]:
            if diag in self.adrg_mapping:
                return self.adrg_mapping[diag]
            for map_code, map_info in self.adrg_mapping.items():
                if diag.startswith(map_code) or map_code.startswith(diag):
                    return map_info

        return None

    def _apply_mcc_cc(
        self,
        icd10_codes: List[str]
    ) -> Tuple[str, List[str]]:
        """应用 MCC/CC 矩阵

        判断病例的 MCC/CC 级别：
        - MCC (Major Complication/Comorbidity): 主要并发症
        - CC (Complication/Comorbidity): 并发症
        - None: 无显著并发症

        Args:
            icd10_codes: ICD-10 诊断码列表

        Returns:
            Tuple[str, List[str]]: (MCC/CC 级别, 原因列表)
        """
        reasons = []

        # 获取 MCC 列表和 CC 列表
        mcc_list = self.mcc_cc_matrix.get("MCC", [])
        cc_list = self.mcc_cc_matrix.get("CC", [])

        # 检查是否有 MCC
        has_mcc = False
        has_cc = False

        for diag in icd10_codes:
            # 检查 MCC
            for mcc in mcc_list:
                if diag.startswith(mcc) or mcc.startswith(diag):
                    has_mcc = True
                    reasons.append(f"存在主要并发症 (MCC): {diag}")
                    break
            if has_mcc:
                break

        # 如果没有 MCC，检查 CC
        if not has_mcc:
            for diag in icd10_codes:
                for cc in cc_list:
                    if diag.startswith(cc) or cc.startswith(diag):
                        has_cc = True
                        reasons.append(f"存在并发症 (CC): {diag}")
                        break
                if has_cc:
                    break

        if has_mcc:
            return "MCC", reasons
        elif has_cc:
            return "CC", reasons
        else:
            return "None", ["无显著并发症"]

    def _get_drg_code(
        self,
        adrg_code: str,
        mcc_cc_level: str,
        adrg_type: str
    ) -> str:
        """获取最终 DRG 代码

        Args:
            adrg_code: ADRG 代码
            mcc_cc_level: MCC/CC 级别
            adrg_type: ADRG 类型（外科/内科/非手术）

        Returns:
            str: DRG 代码
        """
        # 构建查找 key
        key = f"{adrg_code}_{mcc_cc_level}"

        if key in self.drg_grouping_rules:
            return self.drg_grouping_rules[key].get("drg_code", adrg_code)

        # 备选：尝试只用 ADRG 代码查找
        if adrg_code in self.drg_grouping_rules:
            return self.drg_grouping_rules[adrg_code].get("drg_code", adrg_code)

        # 如果都找不到，返回 ADRG 代码 + 后缀
        suffix_map = {"MCC": "1", "CC": "3", "None": "5"}
        suffix = suffix_map.get(mcc_cc_level, "5")

        # 基础 DRG 代码格式: ADRG 码 + 数字后缀
        base_code = adrg_code.replace("A", "").replace("B", "").replace("C", "")[:4]
        return f"{base_code}{suffix}"

    def _get_weight(self, drg_code: str) -> Tuple[str, float]:
        """获取 DRG 权重

        Args:
            drg_code: DRG 代码

        Returns:
            Tuple[str, float]: (DRG 名称, 权重)
        """
        if drg_code in self.drg_weights:
            info = self.drg_weights[drg_code]
            return info.get("drg_name", ""), info.get("weight", 0.0)

        # 备选：模糊匹配
        for code, info in self.drg_weights.items():
            if drg_code.startswith(code[:4]) or code.startswith(drg_code[:4]):
                return info.get("drg_name", ""), info.get("weight", 0.0)

        # 默认值
        return "未分类", 0.0

    def get_adrg_list(self) -> List[Dict[str, Any]]:
        """获取所有 ADRG 列表

        Returns:
            List[Dict[str, Any]]: ADRG 列表
        """
        return list(self.adrg_mapping.values())

    def get_drg_info(self, drg_code: str) -> Optional[Dict[str, Any]]:
        """获取 DRG 详细信息

        Args:
            drg_code: DRG 代码

        Returns:
            Optional[Dict[str, Any]]: DRG 信息
        """
        return self.drg_weights.get(drg_code)


# 便捷函数
def create_engine(data_dir: Optional[Path] = None) -> DRGRuleEngine:
    """创建 DRG 规则引擎实例

    Args:
        data_dir: 数据目录路径

    Returns:
        DRGRuleEngine: 引擎实例
    """
    engine = DRGRuleEngine(data_dir)
    engine.load_mappings()
    return engine
