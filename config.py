# config.py
import os

class Config:
    """配置类，集中管理所有配置项"""
    
    # API推送配置
    API_PUSH_URL = os.getenv("API_PUSH_URL", "http://localhost:8000/api/push")
    MAX_BATCH_SIZE = int(os.getenv("MAX_BATCH_SIZE", "1000"))  # 单次推送上限
    PUSH_TIMEOUT = int(os.getenv("PUSH_TIMEOUT", "30"))  # 推送超时时间（秒）
    PUSH_RETRY_TIMES = int(os.getenv("PUSH_RETRY_TIMES", "3"))  # 推送重试次数
    
    # 功能开关
    ENABLE_PUSH = os.getenv("ENABLE_PUSH", "true").lower() == "true"  # 是否启用推送
    
    # 日志配置
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    LOG_FORMAT = os.getenv("LOG_FORMAT", "%(asctime)s - %(levelname)s - %(message)s")
    LOG_DATE_FORMAT = os.getenv("LOG_DATE_FORMAT", "%Y-%m-%d %H:%M:%S")