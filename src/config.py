"""配置管理模块

从环境变量和 .env 文件读取配置
"""
import os
from pathlib import Path
from typing import Optional
import yaml


class Config:
    """应用配置类"""

    # API Keys
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None

    # API 服务器配置
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    DEBUG: bool = False

    # 日志配置
    LOG_LEVEL: str = "INFO"
    LOG_FILE: Optional[str] = None

    # 数据目录
    DATA_DIR: Path = Path(__file__).parent.parent / "data"

    # DRG 数据文件路径
    ADRG_MAPPING_FILE: Path = None
    OPERATION_MAPPING_FILE: Path = None
    MCC_CC_MATRIX_FILE: Path = None
    DRG_GROUPING_RULES_FILE: Path = None
    DRG_WEIGHTS_FILE: Path = None

    def __init__(self):
        """初始化配置"""
        self._load_env_file()
        self._load_from_env()
        self._init_data_paths()

    def _load_env_file(self):
        """从 .env 文件加载环境变量"""
        env_file = Path(__file__).parent.parent / ".env"
        if env_file.exists():
            with open(env_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, value = line.split("=", 1)
                        os.environ.setdefault(key.strip(), value.strip())

    def _load_from_env(self):
        """从环境变量加载配置"""
        self.OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
        self.ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
        self.API_HOST = os.environ.get("API_HOST", "0.0.0.0")
        self.API_PORT = int(os.environ.get("API_PORT", "8000"))
        self.DEBUG = os.environ.get("DEBUG", "false").lower() == "true"
        self.LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
        self.LOG_FILE = os.environ.get("LOG_FILE")

    def _init_data_paths(self):
        """初始化数据文件路径"""
        self.ADRG_MAPPING_FILE = self.DATA_DIR / "adrg_mapping.json"
        self.OPERATION_MAPPING_FILE = self.DATA_DIR / "operation_mapping.json"
        self.MCC_CC_MATRIX_FILE = self.DATA_DIR / "mcc_cc_matrix.json"
        self.DRG_GROUPING_RULES_FILE = self.DATA_DIR / "drg_grouping_rules.json"
        self.DRG_WEIGHTS_FILE = self.DATA_DIR / "drg_weights.json"

    def has_openai_key(self) -> bool:
        """检查是否有 OpenAI API Key"""
        return bool(self.OPENAI_API_KEY and self.OPENAI_API_KEY != "your_openai_api_key_here")

    def has_anthropic_key(self) -> bool:
        """检查是否有 Anthropic API Key"""
        return bool(self.ANTHROPIC_API_KEY and self.ANTHROPIC_API_KEY != "your_anthropic_api_key_here")

    def has_any_llm_key(self) -> bool:
        """检查是否有任意 LLM API Key"""
        return self.has_openai_key() or self.has_anthropic_key()


# 全局配置实例
config = Config()
