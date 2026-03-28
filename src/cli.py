"""DRG 预分组与漂移预警系统 - CLI 批量分析工具

命令行批量分析工具，支持：
- CSV/JSON 批量病例输入
- 多种输出格式（json/table/summary）
- 漂移病例筛选
- 风险等级过滤
"""

import argparse
import csv
import json
import sys
import os
from pathlib import Path
from typing import List, Dict, Any, Optional

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.drg_engine import DRGRuleEngine
from src.drift_detector import DriftDetector, DriftResult
from src.coding_advisor import CodingAdvisor
from src.config import config


# ANSI 颜色码
class Colors:
    """ANSI 颜色码"""
    RESET = "\033[0m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    GREEN = "\033[92m"
    BLUE = "\033[94m"
    BOLD = "\033[1m"
    DIM = "\033[2m"


def is_color_output() -> bool:
    """判断是否支持彩色输出"""
    return sys.stdout.isatty() and os.name != "nt"


def colored(text: str, color: str) -> str:
    """为文本添加颜色"""
    if is_color_output():
        return f"{color}{text}{Colors.RESET}"
    return text


def parse_args() -> argparse.Namespace:
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        prog="drg-drift-detector",
        description="DRG 预分组与分组漂移预警系统 - CLI 批量分析工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 批量分析 CSV 文件，表格输出
  python main.py cli --input data/sample_cases.csv --format table

  # 仅输出漂移病例，JSON 格式
  python main.py cli --input data/sample_cases.csv --format json --drift-only

  # 摘要报告
  python main.py cli --input data/sample_cases.csv --format summary

  # 仅显示高风险病例
  python main.py cli --input data/sample_cases.csv --drift-only --risk-level high
        """
    )

    parser.add_argument(
        "--input", "-i",
        required=True,
        help="输入 CSV/JSON 文件路径"
    )

    parser.add_argument(
        "--output", "-o",
        default=None,
        help="输出文件路径（默认输出到控制台）"
    )

    parser.add_argument(
        "--format", "-f",
        choices=["json", "table", "summary"],
        default="table",
        help="输出格式：json/table/summary（默认: table）"
    )

    parser.add_argument(
        "--drift-only",
        action="store_true",
        help="仅输出有漂移的病例"
    )

    parser.add_argument(
        "--risk-level",
        choices=["high", "medium", "low", "all"],
        default="all",
        help="按风险等级过滤：high/medium/low/all（默认: all）"
    )

    parser.add_argument(
        "--no-color",
        action="store_true",
        help="禁用彩色输出"
    )

    return parser.parse_args()


def load_cases(file_path: str) -> List[Dict[str, Any]]:
    """从 CSV/JSON 文件加载病例数据

    Args:
        file_path: 文件路径

    Returns:
        List[Dict[str, Any]]: 病例列表
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"输入文件不存在: {file_path}")

    if path.suffix.lower() == ".json":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
            elif isinstance(data, dict) and "cases" in data:
                return data["cases"]
            else:
                raise ValueError("JSON 文件格式错误，应为病例数组或包含 'cases' 键的对象")
    elif path.suffix.lower() == ".csv":
        cases = []
        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # 解析列表字段
                if "secondary_diag_icd10s" in row and row["secondary_diag_icd10s"]:
                    row["secondary_diag_icd10s"] = row["secondary_diag_icd10s"].split(";")
                else:
                    row["secondary_diag_icd10s"] = []

                if "operation_icd9_cm3s" in row and row["operation_icd9_cm3s"]:
                    row["operation_icd9_cm3s"] = row["operation_icd9_cm3s"].split(";")
                else:
                    row["operation_icd9_cm3s"] = []

                # 转换数值字段
                if "age" in row:
                    row["age"] = int(row["age"])

                cases.append(row)
        return cases
    else:
        raise ValueError(f"不支持的文件格式: {path.suffix}，仅支持 CSV 和 JSON")


def process_case(
    case: Dict[str, Any],
    engine: DRGRuleEngine,
    drift_detector: DriftDetector,
    coding_advisor: CodingAdvisor
) -> Dict[str, Any]:
    """处理单个病例

    Args:
        case: 病例数据
        engine: DRG 规则引擎
        drift_detector: 漂移检测器
        coding_advisor: 编码建议器

    Returns:
        Dict[str, Any]: 处理结果
    """
    # 提取 ICD 编码
    icd10_codes = [case["main_diag_icd10"]]
    if case.get("secondary_diag_icd10s"):
        icd10_codes.extend(case["secondary_diag_icd10s"])

    icd9_cm3_codes = case.get("operation_icd9_cm3s", [])

    # DRG 分组
    engine_result = engine.group_drg(
        icd10_codes=icd10_codes,
        icd9_cm3_codes=icd9_cm3_codes,
        age=case["age"],
        gender=case.get("gender", "M")
    )

    # 漂移检测
    drift_result = None
    if case.get("expected_drg_code"):
        drift_result = drift_detector.detect_drift(
            expected_drg=case["expected_drg_code"],
            actual_drg=engine_result.drg_code,
            case_info=case
        )

    # 编码建议
    target_hint = case.get("expected_drg_code")
    advice = coding_advisor.suggest_coding(
        case_info=case,
        current_drg=engine_result.drg_code,
        target_drg_hint=target_hint
    )

    return {
        "patient_id": case.get("patient_id", "Unknown"),
        "main_diag": case["main_diag_icd10"],
        "actual_drg": engine_result.drg_code,
        "actual_drg_name": engine_result.drg_name,
        "actual_weight": engine_result.weight,
        "expected_drg": case.get("expected_drg_code", ""),
        "drift_result": drift_result,
        "drift_detected": drift_result.has_drift if drift_result else False,
        "suggestions": advice.suggestions
    }


def process_batch(
    cases: List[Dict[str, Any]],
    engine: DRGRuleEngine,
    drift_detector: DriftDetector,
    coding_advisor: CodingAdvisor
) -> List[Dict[str, Any]]:
    """批量处理病例

    Args:
        cases: 病例列表
        engine: DRG 规则引擎
        drift_detector: 漂移检测器
        coding_advisor: 编码建议器

    Returns:
        List[Dict[str, Any]]: 处理结果列表
    """
    results = []
    for case in cases:
        try:
            result = process_case(case, engine, drift_detector, coding_advisor)
            results.append(result)
        except Exception as e:
            print(f"处理病例 {case.get('patient_id', 'Unknown')} 时出错: {e}", file=sys.stderr)
    return results


def filter_results(
    results: List[Dict[str, Any]],
    drift_only: bool,
    risk_level: str
) -> List[Dict[str, Any]]:
    """过滤结果

    Args:
        results: 原始结果列表
        drift_only: 是否仅保留漂移病例
        risk_level: 风险等级过滤

    Returns:
        List[Dict[str, Any]]: 过滤后的结果
    """
    filtered = []

    for r in results:
        # 漂移过滤
        if drift_only and not r["drift_detected"]:
            continue

        # 风险等级过滤
        if risk_level != "all":
            if r["drift_result"] is None:
                continue
            level_map = {"high": "高", "medium": "中", "low": "低"}
            target_level = level_map.get(risk_level, "")
            if r["drift_result"].risk_level != target_level:
                continue

        filtered.append(r)

    return filtered


def format_output_table(results: List[Dict[str, Any]]) -> str:
    """格式化输出为表格

    Args:
        results: 处理结果列表

    Returns:
        str: 表格格式的字符串
    """
    if not results:
        return "无数据"

    use_color = is_color_output()

    # 表头
    header = f"{'患者ID':<12} {'主诊断':<10} {'预期DRG':<10} {'实际DRG':<10} {'权重差':<8} {'漂移类型':<10} {'风险':<4} {'说明'}"
    separator = "-" * 100

    lines = []
    lines.append(colored(separator, Colors.DIM))
    lines.append(header)
    lines.append(colored(separator, Colors.DIM))

    for r in results:
        drift = r["drift_result"]

        # 风险等级颜色
        if use_color:
            if drift and drift.risk_level == "高":
                risk_str = colored("高", Colors.RED)
            elif drift and drift.risk_level == "中":
                risk_str = colored("中", Colors.YELLOW)
            else:
                risk_str = colored("低", Colors.GREEN)
        else:
            risk_str = drift.risk_level if drift else "低"

        # 漂移类型
        drift_type = drift.drift_type if drift else "无漂移"
        if use_color:
            if drift_type == "严重漂移":
                drift_type_str = colored(drift_type, Colors.RED + Colors.BOLD)
            elif drift_type == "显著漂移":
                drift_type_str = colored(drift_type, Colors.YELLOW)
            elif drift_type == "轻微漂移":
                drift_type_str = colored(drift_type, Colors.BLUE)
            else:
                drift_type_str = colored(drift_type, Colors.GREEN)
        else:
            drift_type_str = drift_type

        # 权重差
        weight_diff = f"{drift.weight_diff:.2f}" if drift else "0.00"

        # 说明
        explanation = drift.explanation[:40] + "..." if drift and len(drift.explanation) > 40 else (drift.explanation if drift else "")

        line = (
            f"{r['patient_id']:<12} "
            f"{r['main_diag']:<10} "
            f"{r['expected_drg'] or '-':<10} "
            f"{r['actual_drg']:<10} "
            f"{weight_diff:<8} "
            f"{drift_type_str:<10} "
            f"{risk_str:<4} "
            f"{explanation}"
        )
        lines.append(line)

    lines.append(colored(separator, Colors.DIM))

    return "\n".join(lines)


def format_output_json(results: List[Dict[str, Any]]) -> str:
    """格式化输出为 JSON

    Args:
        results: 处理结果列表

    Returns:
        str: JSON 格式的字符串
    """
    output = []
    for r in results:
        item = {
            "patient_id": r["patient_id"],
            "main_diag": r["main_diag"],
            "actual_drg": r["actual_drg"],
            "actual_drg_name": r["actual_drg_name"],
            "actual_weight": r["actual_weight"],
            "expected_drg": r["expected_drg"],
        }

        if r["drift_result"]:
            item["drift"] = {
                "drift_type": r["drift_result"].drift_type,
                "weight_diff": r["drift_result"].weight_diff,
                "risk_level": r["drift_result"].risk_level,
                "expected_weight": r["drift_result"].expected_weight,
                "actual_weight": r["drift_result"].actual_weight,
                "explanation": r["drift_result"].explanation,
                "recommendations": r["drift_result"].recommendations
            }

        if r["suggestions"]:
            item["suggestions"] = [
                {
                    "type": s.suggestion_type,
                    "code": s.code,
                    "name": s.name,
                    "reason": s.reason,
                    "expected_weight_change": s.expected_weight_change,
                    "confidence": s.confidence
                }
                for s in r["suggestions"]
            ]

        output.append(item)

    return json.dumps(output, ensure_ascii=False, indent=2)


def format_output_summary(results: List[Dict[str, Any]]) -> str:
    """格式化输出为摘要报告

    Args:
        results: 处理结果列表

    Returns:
        str: 摘要报告字符串
    """
    if not results:
        return "无数据"

    use_color = is_color_output()

    total = len(results)
    drift_cases = sum(1 for r in results if r["drift_detected"])
    no_drift = total - drift_cases

    # 风险分布
    high_risk = sum(1 for r in results if r["drift_result"] and r["drift_result"].risk_level == "高")
    medium_risk = sum(1 for r in results if r["drift_result"] and r["drift_result"].risk_level == "中")
    low_risk = sum(1 for r in results if r["drift_result"] and r["drift_result"].risk_level == "低")

    # 漂移类型分布
    severe = sum(1 for r in results if r["drift_result"] and r["drift_result"].drift_type == "严重漂移")
    significant = sum(1 for r in results if r["drift_result"] and r["drift_result"].drift_type == "显著漂移")
    minor = sum(1 for r in results if r["drift_result"] and r["drift_result"].drift_type == "轻微漂移")
    none = sum(1 for r in results if r["drift_result"] and r["drift_result"].drift_type == "无漂移")

    # 平均权重差
    weight_diffs = [r["drift_result"].weight_diff for r in results if r["drift_result"]]
    avg_weight_diff = sum(weight_diffs) / len(weight_diffs) if weight_diffs else 0

    lines = []
    lines.append("")
    lines.append(colored("=" * 60, Colors.BOLD + Colors.BLUE))
    lines.append(colored("  DRG 分组漂移分析摘要报告", Colors.BOLD + Colors.BLUE))
    lines.append(colored("=" * 60, Colors.BOLD + Colors.BLUE))
    lines.append("")

    # 总体统计
    lines.append(colored("【总体统计】", Colors.BOLD))
    lines.append(f"  总病例数:     {total}")
    lines.append(f"  漂移病例数:   {drift_cases} ({drift_cases/total*100:.1f}%)" if total > 0 else f"  漂移病例数:   0")
    lines.append(f"  无漂移病例:   {no_drift} ({no_drift/total*100:.1f}%)" if total > 0 else f"  无漂移病例:   0")
    lines.append("")

    # 风险分布
    lines.append(colored("【风险等级分布】", Colors.BOLD))
    if use_color:
        lines.append(f"  高风险:       {colored(str(high_risk), Colors.RED)} ({high_risk/total*100:.1f}%)" if total > 0 else f"  高风险:       0")
        lines.append(f"  中风险:       {colored(str(medium_risk), Colors.YELLOW)} ({medium_risk/total*100:.1f}%)" if total > 0 else f"  中风险:       0")
        lines.append(f"  低风险:       {colored(str(low_risk), Colors.GREEN)} ({low_risk/total*100:.1f}%)" if total > 0 else f"  低风险:       0")
    else:
        lines.append(f"  高风险:       {high_risk} ({high_risk/total*100:.1f}%)" if total > 0 else f"  高风险:       0")
        lines.append(f"  中风险:       {medium_risk} ({medium_risk/total*100:.1f}%)" if total > 0 else f"  中风险:       0")
        lines.append(f"  低风险:       {low_risk} ({low_risk/total*100:.1f}%)" if total > 0 else f"  低风险:       0")
    lines.append("")

    # 漂移类型分布
    lines.append(colored("【漂移类型分布】", Colors.BOLD))
    lines.append(f"  严重漂移:     {severe}")
    lines.append(f"  显著漂移:     {significant}")
    lines.append(f"  轻微漂移:     {minor}")
    lines.append(f"  无漂移:       {none}")
    lines.append("")

    # 权重差异
    lines.append(colored("【权重差异统计】", Colors.BOLD))
    lines.append(f"  平均权重差:   {avg_weight_diff:.3f}")
    lines.append(f"  最大权重差:   {max(weight_diffs):.3f}" if weight_diffs else "  最大权重差:   0.000")
    lines.append(f"  最小权重差:   {min(weight_diffs):.3f}" if weight_diffs else "  最小权重差:   0.000")
    lines.append("")

    # 高风险病例列表
    if high_risk > 0:
        lines.append(colored("【高风险病例】", Colors.BOLD + Colors.RED))
        for r in results:
            if r["drift_result"] and r["drift_result"].risk_level == "高":
                lines.append(f"  - {r['patient_id']}: {r['expected_drg']} → {r['actual_drg']} (差: {r['drift_result'].weight_diff:.2f})")
        lines.append("")

    lines.append(colored("=" * 60, Colors.BOLD + Colors.BLUE))
    lines.append("")

    return "\n".join(lines)


def main():
    """CLI 主入口"""
    args = parse_args()

    # 全局禁用颜色
    if args.no_color:
        os.environ["FORCE_COLOR"] = "0"

    # 加载病例
    try:
        cases = load_cases(args.input)
    except FileNotFoundError as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"错误: 加载病例数据失败 - {e}", file=sys.stderr)
        sys.exit(1)

    if not cases:
        print("警告: 输入文件中没有病例数据", file=sys.stderr)
        sys.exit(0)

    print(f"已加载 {len(cases)} 条病例数据", file=sys.stderr)

    # 初始化引擎
    engine = DRGRuleEngine(data_dir=config.DATA_DIR)
    engine.load_mappings()

    drift_detector = DriftDetector(drg_engine=engine)
    coding_advisor = CodingAdvisor()

    # 处理病例
    results = process_batch(cases, engine, drift_detector, coding_advisor)

    # 过滤结果
    filtered_results = filter_results(
        results,
        drift_only=args.drift_only,
        risk_level=args.risk_level
    )

    # 格式化输出
    if args.format == "json":
        output = format_output_json(filtered_results)
    elif args.format == "summary":
        output = format_output_summary(filtered_results)
    else:  # table
        output = format_output_table(filtered_results)

    # 输出
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"结果已保存到: {args.output}")
    else:
        print(output)


if __name__ == "__main__":
    main()