"""DRG 预分组与分组漂移预警系统 - 主入口

根据命令行参数决定启动 CLI 模式或 API 模式：
- CLI 模式: python main.py cli --input data/sample_cases.csv --format table
- API 模式: python main.py api --port 8000
"""

import sys
import argparse
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent))


def run_cli():
    """运行 CLI 模式"""
    from src.cli import main as cli_main
    cli_main()


def run_api(port: int = 8000, host: str = "0.0.0.0", reload: bool = False):
    """运行 API 模式

    Args:
        port: 端口号，默认 8000
        host: 主机地址，默认 0.0.0.0
        reload: 是否启用热重载，默认 False
    """
    import uvicorn
    from src.api import app

    print(f"启动 DRG API 服务...")
    print(f"API 文档: http://{host}:{port}/docs")
    print(f"健康检查: http://{host}:{port}/health")

    uvicorn.run(
        app,
        host=host,
        port=port,
        reload=reload,
    )


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        prog="drg-drift-detector",
        description="DRG 预分组与分组漂移预警系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
运行模式:
  cli              运行 CLI 批量分析模式
  api              运行 FastAPI 服务模式

CLI 模式示例:
  python main.py cli --input data/sample_cases.csv --format table
  python main.py cli --input data/sample_cases.csv --format json --drift-only
  python main.py cli --input data/sample_cases.csv --format summary --risk-level high

API 模式示例:
  python main.py api
  python main.py api --port 8000
  python main.py api --host 127.0.0.1 --port 9000

使用 run_api.py 启动 API（更便捷）:
  python run_api.py
        """
    )

    subparsers = parser.add_subparsers(dest="mode", required=True, help="运行模式")

    # CLI 子命令
    cli_parser = subparsers.add_parser("cli", help="CLI 批量分析模式")
    cli_parser.add_argument(
        "--input", "-i",
        required=True,
        help="输入 CSV/JSON 文件路径"
    )
    cli_parser.add_argument(
        "--output", "-o",
        default=None,
        help="输出文件路径（默认输出到控制台）"
    )
    cli_parser.add_argument(
        "--format", "-f",
        choices=["json", "table", "summary"],
        default="table",
        help="输出格式：json/table/summary（默认: table）"
    )
    cli_parser.add_argument(
        "--drift-only",
        action="store_true",
        help="仅输出有漂移的病例"
    )
    cli_parser.add_argument(
        "--risk-level",
        choices=["high", "medium", "low", "all"],
        default="all",
        help="按风险等级过滤：high/medium/low/all（默认: all）"
    )
    cli_parser.add_argument(
        "--no-color",
        action="store_true",
        help="禁用彩色输出"
    )

    # API 子命令
    api_parser = subparsers.add_parser("api", help="FastAPI 服务模式")
    api_parser.add_argument(
        "--port", "-p",
        type=int,
        default=8000,
        help="端口号（默认: 8000）"
    )
    api_parser.add_argument(
        "--host", "-H",
        default="0.0.0.0",
        help="主机地址（默认: 0.0.0.0）"
    )
    api_parser.add_argument(
        "--reload",
        action="store_true",
        help="启用热重载（开发模式）"
    )

    return parser.parse_args()


def main():
    """主入口"""
    args = parse_args()

    if args.mode == "cli":
        # 设置 CLI 参数到 sys.argv
        sys.argv = ["drg-drift-detector"]
        if hasattr(args, "input"):
            sys.argv.extend(["--input", args.input])
        if args.output:
            sys.argv.extend(["--output", args.output])
        if args.format:
            sys.argv.extend(["--format", args.format])
        if args.drift_only:
            sys.argv.append("--drift-only")
        if args.risk_level and args.risk_level != "all":
            sys.argv.extend(["--risk-level", args.risk_level])
        if args.no_color:
            sys.argv.append("--no-color")

        run_cli()

    elif args.mode == "api":
        run_api(port=args.port, host=args.host, reload=args.reload)


if __name__ == "__main__":
    main()