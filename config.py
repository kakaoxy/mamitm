# config.py

import os

from dotenv import load_dotenv
from typing import Optional

load_dotenv()



def get_env_var(var_name: str, default_value: str) -> str:

    """获取环境变量值，如果未设置则返回默认值"""

    return os.getenv(var_name, default_value)



def get_env_int(var_name: str, default_value: int) -> int:

    """获取环境变量值并转换为整数，如果转换失败则返回默认值"""

    try:

        return int(get_env_var(var_name, str(default_value)))

    except ValueError:

        print(f"警告: 环境变量 {var_name} 的值不是有效的整数，使用默认值 {default_value}")

        return default_value



def get_env_bool(var_name: str, default_value: bool) -> bool:

    """获取环境变量值并转换为布尔值"""

    value = get_env_var(var_name, str(default_value)).lower()

    return value in ("true", "1", "yes", "on", "y")



class Config:

    """配置类，集中管理所有配置项"""

    

    # API推送配置

    API_PUSH_URL: str = get_env_var("API_PUSH_URL", "http://127.0.0.1:8000/api/v1/push")

    API_KEY: str = get_env_var("API_KEY", "")  # API密钥，通过环境变量配置，勿硬编码

    MAX_BATCH_SIZE: int = get_env_int("MAX_BATCH_SIZE", 1000)  # 单次推送上限

    PUSH_TIMEOUT: int = get_env_int("PUSH_TIMEOUT", 30)  # 推送超时时间（秒）

    PUSH_RETRY_TIMES: int = get_env_int("PUSH_RETRY_TIMES", 3)  # 推送重试次数（单次HTTP请求级别）

    BATCH_RETRY_TIMES: int = get_env_int("BATCH_RETRY_TIMES", 3)  # 跨批次失败重试次数（HTTP重试耗尽后，把失败记录并入下一批再推）
    
    # 代理配置（用于推送请求）
    # PUSH_PROXY: str = get_env_var("PUSH_PROXY", "http://127.0.0.1:7897")  # 推送时使用的代理

    

    # 功能开关

    ENABLE_PUSH: bool = get_env_bool("ENABLE_PUSH", True)  # 是否启用推送

    

    # 日志配置

    LOG_LEVEL: str = get_env_var("LOG_LEVEL", "INFO")

    LOG_FORMAT: str = get_env_var("LOG_FORMAT", "%(asctime)s - %(levelname)s - %(message)s")

    LOG_DATE_FORMAT: str = get_env_var("LOG_DATE_FORMAT", "%Y-%m-%d %H:%M:%S")