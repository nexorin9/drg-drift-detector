"""DRG 预分组与分组漂移预警系统 - API 便捷启动脚本

提供更便捷的 API 启动方式，无需记忆完整命令。

用法:
    python run_api.py              # 启动默认配置 (0.0.0.0:8000)
    python run_api.py --port 9000 # 指定端口
    python run_api.py --reload     # 启用热重载（开发模式）
"""

import sys
import argparse
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent))


def main():
    """启动 API 服务"""
    parser = argparse.ArgumentParser(
        description="DRG API 便捷启动",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
    python run_api.py
    python run_api.py --port 9000
    python run_api.py --host 127.0.0.1 --port 8000
    python run_api.py --reload
        """
    )
    parser.add_argument(
        "--port", "-p",
        type=int,
        default=8000,
        help="端口号（默认: 8000）"
    )
    parser.add_argument(
        "--host", "-H",
        default="0.0.0.0",
        help="主机地址（默认: 0.0.0.0）"
    )
    parser.add_argument(
        "--reload",
        action="store_true",
        help="启用热重载（开发模式）"
    )

    args = parser.parse_args()

    import uvicorn
    from src.api import app

    print("=" * 50)
    print("  DRG 预分组与分组漂移预警系统")
    print("  API 服务启动中...")
    print("=" * 50)
    print(f"  主机: {args.host}")
    print(f"  端口: {args.port}")
    print(f"  热重载: {'启用' if args.reload else '禁用'}")
    print("=" * 50)
    print()
    print(f"  API 文档: http://localhost:{args.port}/docs")
    print(f"  健康检查: http://localhost:{args.port}/health")
    print()
    print("  按 Ctrl+C 停止服务")
    print("=" * 50)
    print()

    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()